from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime

db = SQLAlchemy()


class User(UserMixin, db.Model):
    """Модель пользователя"""
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    is_active = db.Column(db.Boolean, default=True)

    emails = db.relationship('EmailHistory', backref='user', lazy=True, cascade='all, delete-orphan')


class EmailHistory(db.Model):
    """История отправок писем"""
    __tablename__ = 'email_history'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    subject = db.Column(db.String(255), nullable=False)
    recipient = db.Column(db.String(120), nullable=False)
    content_preview = db.Column(db.String(500))
    status = db.Column(db.String(50), default='sent')
    sent_at = db.Column(db.DateTime, default=datetime.utcnow)
    is_bulk = db.Column(db.Boolean, default=False)