import hashlib
import re
import secrets
from datetime import timedelta, timezone
from urllib.parse import urlparse

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_user, logout_user
from sqlalchemy import func

from app import db
from app.models import Conversation, Document, User, Workspace, WorkspaceInvite, WorkspaceMember, utcnow
from app.workspaces import current_membership

auth_bp = Blueprint("auth", __name__)
PUBLIC_ENDPOINTS = {"auth.login", "auth.setup", "auth.accept_invite", "auth.logout", "health", "static"}


@auth_bp.before_app_request
def require_authentication():
    if request.endpoint in PUBLIC_ENDPOINTS or current_user.is_authenticated:
        return None
    if request.path.startswith("/api/") or request.is_json:
        return {"error": "Authentication required."}, 401
    return redirect(url_for("auth.login", next=request.full_path))


def _email(value):
    value = (value or "").strip().lower()
    if len(value) > 320 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
        return None
    return value


def _safe_next(value):
    if not value:
        return None
    parsed = urlparse(value)
    if (
        parsed.scheme
        or parsed.netloc
        or "\\" in value
        or any(ord(char) < 32 for char in value)
        or not value.startswith("/")
        or value.startswith("//")
    ):
        return None
    return value


def _invite_for_token(token):
    if not token or len(token) > 200:
        abort(404)
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    invite = WorkspaceInvite.query.filter_by(token_hash=token_hash).first_or_404()
    expires_at = invite.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if invite.accepted_at or expires_at <= utcnow():
        abort(410)
    return invite


@auth_bp.route("/setup", methods=["GET", "POST"])
def setup():
    if User.query.count():
        return redirect(url_for("auth.login"))

    setup_token = current_app.config.get("SETUP_TOKEN")
    if setup_token:
        supplied_token = request.form.get("setup_token", "") if request.method == "POST" else ""
        if request.method == "POST" and not secrets.compare_digest(setup_token, supplied_token):
            abort(403)
    elif request.remote_addr not in {"127.0.0.1", "::1"}:
        abort(403)

    if request.method == "POST":
        name = (request.form.get("workspace_name") or "").strip()
        email = _email(request.form.get("email"))
        password = request.form.get("password") or ""
        if not name or len(name) > 120 or not email or len(password) < 12:
            flash("Enter a workspace name, valid email, and password with at least 12 characters.", "error")
            return render_template("setup.html", setup_token_required=bool(setup_token))
        if User.query.filter(func.lower(User.email) == email).first():
            flash("An account already uses that email.", "error")
            return render_template("setup.html", setup_token_required=bool(setup_token))

        user = User(email=email)
        user.set_password(password)
        workspace = Workspace(
            name=name,
            plan="trial",
            document_limit=current_app.config["WORKSPACE_DEFAULT_DOCUMENT_LIMIT"],
            question_limit=current_app.config["WORKSPACE_DEFAULT_QUESTION_LIMIT"],
            questions_period=utcnow().strftime("%Y-%m"),
        )
        db.session.add_all([user, workspace])
        db.session.flush()
        db.session.add(WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="owner"))
        Document.query.filter(Document.workspace_id.is_(None)).update(
            {Document.workspace_id: workspace.id}, synchronize_session=False
        )
        Document.query.filter(Document.family_id.is_(None)).update(
            {Document.family_id: Document.id}, synchronize_session=False
        )
        Conversation.query.filter(Conversation.workspace_id.is_(None)).update(
            {Conversation.workspace_id: workspace.id}, synchronize_session=False
        )
        Conversation.query.filter(Conversation.user_id.is_(None)).update(
            {Conversation.user_id: user.id}, synchronize_session=False
        )
        db.session.commit()
        login_user(user)
        session["active_workspace_id"] = workspace.id
        flash("Workspace created. Invite teammates from Workspace settings.", "success")
        return redirect(url_for("main.index"))

    return render_template("setup.html", setup_token_required=bool(setup_token))


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.index"))
    if not User.query.count():
        return redirect(url_for("auth.setup"))
    if request.method == "POST":
        email = _email(request.form.get("email"))
        password = request.form.get("password") or ""
        user = User.query.filter(func.lower(User.email) == (email or "")).first()
        if not user or not user.is_active or not user.check_password(password):
            flash("Email or password is incorrect.", "error")
        else:
            login_user(user)
            membership = current_membership()
            if membership:
                session["active_workspace_id"] = membership.workspace_id
            return redirect(_safe_next(request.form.get("next")) or _safe_next(request.args.get("next")) or url_for("main.index"))
    return render_template("login.html", next_url=_safe_next(request.args.get("next")))


@auth_bp.post("/logout")
def logout():
    logout_user()
    session.clear()
    flash("You have been signed out.", "success")
    return redirect(url_for("auth.login"))


@auth_bp.route("/invites/<token>", methods=["GET", "POST"])
def accept_invite(token):
    invite = _invite_for_token(token)
    email = invite.email.lower()
    existing_user = User.query.filter(func.lower(User.email) == email).first()
    if current_user.is_authenticated and current_user.email.lower() != email:
        abort(403)

    if existing_user and not current_user.is_authenticated:
        return render_template("invite.html", invite=invite, token=token, existing_user=True)

    if request.method == "POST":
        user = existing_user
        if user is None:
            password = request.form.get("password") or ""
            if len(password) < 12:
                flash("Choose a password with at least 12 characters.", "error")
                return render_template("invite.html", invite=invite, token=token, existing_user=False)
            user = User(email=email)
            user.set_password(password)
            db.session.add(user)
            db.session.flush()
        if not current_user.is_authenticated:
            login_user(user)
        if not WorkspaceMember.query.filter_by(workspace_id=invite.workspace_id, user_id=user.id).first():
            db.session.add(WorkspaceMember(
                workspace_id=invite.workspace_id,
                user_id=user.id,
                role=invite.role,
            ))
        invite.accepted_at = utcnow()
        db.session.commit()
        session["active_workspace_id"] = invite.workspace_id
        flash("You joined the workspace.", "success")
        return redirect(url_for("main.index"))

    return render_template("invite.html", invite=invite, token=token, existing_user=existing_user is not None)


@auth_bp.post("/workspace/select")
def select_workspace():
    workspace_id = request.form.get("workspace_id", type=int)
    membership = WorkspaceMember.query.filter_by(
        workspace_id=workspace_id,
        user_id=current_user.id,
    ).first()
    if not membership:
        abort(404)
    session["active_workspace_id"] = membership.workspace_id
    return redirect(url_for("main.index"))


@auth_bp.post("/workspace/invite")
def create_invite():
    membership = current_membership()
    if not membership or membership.role != "owner":
        abort(403)
    email = _email(request.form.get("email"))
    role = request.form.get("role", "member")
    if not email or role not in {"member", "reviewer"}:
        flash("Enter a valid email address and role.", "error")
        return redirect(url_for("main.workspace"))
    existing_member = (
        db.session.query(WorkspaceMember.id)
        .join(User)
        .filter(
            WorkspaceMember.workspace_id == membership.workspace_id,
            func.lower(User.email) == email,
        )
        .first()
    )
    if existing_member:
        flash("That person is already a workspace member.", "error")
        return redirect(url_for("main.workspace"))

    token = secrets.token_urlsafe(32)
    invite = WorkspaceInvite(
        workspace_id=membership.workspace_id,
        invited_by_id=current_user.id,
        email=email,
        role=role,
        token_hash=hashlib.sha256(token.encode("utf-8")).hexdigest(),
        expires_at=utcnow() + timedelta(days=7),
    )
    db.session.add(invite)
    db.session.commit()
    invite_url = url_for("auth.accept_invite", token=token, _external=True)
    flash(f"Invite created; copy this link within 7 days: {invite_url}", "success")
    return redirect(url_for("main.workspace"))
