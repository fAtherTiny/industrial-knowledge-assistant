import pytest
from app import create_app, db
from config import Config
class TestConfig(Config):
    TESTING = True
    WTF_CSRF_ENABLED = False
    SECRET_KEY = "test-key"
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    DATA_FOLDER = "/tmp/ika-test-data"
    UPLOAD_FOLDER = "/tmp/ika-test-data/documents"
    ANSWER_PROVIDER = "deterministic"
@pytest.fixture()
def app():
    import os
    os.makedirs(TestConfig.UPLOAD_FOLDER, exist_ok=True)
    app = create_app(TestConfig)
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()
@pytest.fixture()
def client(app):
    return app.test_client()
