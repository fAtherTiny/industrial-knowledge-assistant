from flask import session
from flask_login import current_user

from app.models import WorkspaceMember


def memberships_for_user():
    if not current_user.is_authenticated:
        return []
    return (
        WorkspaceMember.query
        .filter_by(user_id=current_user.id)
        .order_by(WorkspaceMember.workspace_id)
        .all()
    )


def current_membership():
    memberships = memberships_for_user()
    if not memberships:
        session.pop("active_workspace_id", None)
        return None
    workspace_id = session.get("active_workspace_id")
    for membership in memberships:
        if membership.workspace_id == workspace_id:
            return membership
    session["active_workspace_id"] = memberships[0].workspace_id
    return memberships[0]


def current_workspace():
    membership = current_membership()
    return membership.workspace if membership else None
