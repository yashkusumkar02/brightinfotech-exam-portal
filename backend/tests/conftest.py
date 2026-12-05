"""Shared pytest session fixture for initializing and cleaning up the test database."""

import os
import sys

import pytest

os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite:///./test_brightinfotech.db"
os.environ["SANDBOX_MODE"] = "local_isolated"

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.database import Base, SessionLocal, engine
from app.models.models import Admin, InstituteSettings
from app.security.auth import hash_password


@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        db.add(InstituteSettings(institute_name="BrightInfoTech"))
        db.add(
            Admin(
                email="teacher@brightinfotech.example",
                full_name="Lead Python Instructor",
                password_hash=hash_password("AdminSecret!123"),
                is_active=True,
            )
        )
        db.commit()
    finally:
        db.close()
    yield
    Base.metadata.drop_all(bind=engine)
    if os.path.exists("./test_brightinfotech.db"):
        try:
            os.remove("./test_brightinfotech.db")
        except OSError:
            pass


@pytest.fixture(scope="session", autouse=True)
def stabilize_ist_exam_window_clock():
    """Keep exam-start clock at 14:00 IST so late-night test runs don't fail 23:59-ending test fixtures."""
    import app.api.student_exam as se

    real_now = se._current_ist_now
    se._current_ist_now = lambda: real_now().replace(hour=14, minute=0, second=0, microsecond=0)
    yield
    se._current_ist_now = real_now
