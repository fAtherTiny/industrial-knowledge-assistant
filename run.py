from app import create_app, db
from flask_migrate import upgrade
app = create_app()
@app.cli.command("init-db")
def init_db():
    """Create database tables for local development."""
    with app.app_context():
        db.create_all()
        print("Database initialized.")
if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(__import__("os").getenv("PORT","5000")), debug=False)
