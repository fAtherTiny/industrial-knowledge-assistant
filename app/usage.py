from sqlalchemy import case, update

from app import db
from app.models import Workspace, utcnow


def reserve_question(workspace_id):
    month = utcnow().strftime("%Y-%m")
    workspace = db.session.get(Workspace, workspace_id)
    if workspace is None:
        return None

    if workspace.questions_period != month:
        result = db.session.execute(
            update(Workspace)
            .where(Workspace.id == workspace_id, Workspace.questions_period != month)
            .values(questions_period=month, questions_used=1)
        )
        if not result.rowcount:
            result = db.session.execute(
                update(Workspace)
                .where(
                    Workspace.id == workspace_id,
                    Workspace.questions_period == month,
                    (Workspace.question_limit <= 0) | (Workspace.questions_used < Workspace.question_limit),
                )
                .values(questions_used=Workspace.questions_used + 1)
            )
    else:
        result = db.session.execute(
            update(Workspace)
            .where(
                Workspace.id == workspace_id,
                (Workspace.question_limit <= 0) | (Workspace.questions_used < Workspace.question_limit),
            )
            .values(questions_used=Workspace.questions_used + 1)
        )

    if result.rowcount:
        db.session.commit()
        return month
    db.session.rollback()
    return None


def release_question(workspace_id, month):
    db.session.execute(
        update(Workspace)
        .where(Workspace.id == workspace_id, Workspace.questions_period == month)
        .values(questions_used=case(
            (Workspace.questions_used > 0, Workspace.questions_used - 1),
            else_=0,
        ))
    )
    db.session.commit()
