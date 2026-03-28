from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_login import LoginManager, login_required, current_user
from dotenv import load_dotenv
import yagmail
import os
import logging
import time
from datetime import datetime
from models import db, User, EmailHistory
from auth import auth

load_dotenv()

app = Flask(__name__)
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'default-secret-key')

# Настройка базы данных
app.config[
    'SQLALCHEMY_DATABASE_URI'] = f"mysql+pymysql://{os.getenv('DB_USER')}:{os.getenv('DB_PASSWORD')}@{os.getenv('DB_HOST')}/{os.getenv('DB_NAME')}"
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)
login_manager = LoginManager()
login_manager.login_view = 'auth.login'
login_manager.init_app(app)

app.register_blueprint(auth)

logging.basicConfig(level=logging.INFO)


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


# ========== ПОЧТОВЫЙ ОТПРАВИТЕЛЬ ==========
class EmailSender:
    def __init__(self):
        self.email = os.getenv('EMAIL')
        self.password = os.getenv('PASSWORD')
        self.yag = None
        self.connected = False

    def connect(self):
        try:
            self.yag = yagmail.SMTP(self.email, self.password)
            self.connected = True
            logging.info(f"Подключено к {self.email}")
            return True, "Подключено к Gmail!"
        except Exception as e:
            self.connected = False
            return False, str(e)

    def send_single(self, to_email, subject, content):
        if not self.connected:
            success, msg = self.connect()
            if not success:
                return False, msg
        try:
            self.yag.send(to=to_email, subject=subject, contents=content)
            return True, "Письмо отправлено!"
        except Exception as e:
            return False, str(e)

    def send_bulk(self, recipients_list, subject, content, delay=2):
        if not self.connected:
            success, msg = self.connect()
            if not success:
                return 0, len(recipients_list), [], msg
        results = []
        success_count = 0
        for i, email in enumerate(recipients_list):
            email = email.strip()
            if not email or '@' not in email:
                results.append({'email': email, 'status': 'error', 'message': 'Неверный email'})
                continue
            try:
                self.yag.send(to=email, subject=subject, contents=content)
                success_count += 1
                results.append({'email': email, 'status': 'success', 'message': 'Отправлено'})
            except Exception as e:
                results.append({'email': email, 'status': 'error', 'message': str(e)})
            if i < len(recipients_list) - 1:
                time.sleep(delay)
        return success_count, len(recipients_list), results, "Рассылка завершена"


sender = EmailSender()


# ========== МАРШРУТЫ ==========

@app.route('/')
def index():
    return render_template('index.html')


@app.route('/dashboard')
@login_required
def dashboard():
    total_emails = EmailHistory.query.filter_by(user_id=current_user.id).count()
    return render_template('dashboard.html', total_emails=total_emails)


@app.route('/history')
@login_required
def history():
    page = request.args.get('page', 1, type=int)
    emails = EmailHistory.query.filter_by(user_id=current_user.id).order_by(EmailHistory.sent_at.desc()).paginate(
        page=page, per_page=20)
    return render_template('history.html', emails=emails)


@app.route('/send_single', methods=['POST'])
@login_required
def send_single():
    to_email = request.form.get('to_email')
    subject = request.form.get('subject')
    content = request.form.get('content')

    if not all([to_email, subject, content]):
        flash('Заполните все поля', 'danger')
        return redirect(url_for('dashboard'))

    success, message = sender.send_single(to_email, subject, content)

    history = EmailHistory(
        user_id=current_user.id,
        subject=subject,
        recipient=to_email,
        content_preview=content[:200],
        status='sent' if success else 'failed',
        is_bulk=False
    )
    db.session.add(history)
    db.session.commit()

    flash(message, 'success' if success else 'danger')
    return redirect(url_for('dashboard'))


@app.route('/send_bulk', methods=['POST'])
@login_required
def send_bulk():
    subject = request.form.get('subject_bulk')
    content = request.form.get('content_bulk')
    recipients_text = request.form.get('recipients_text')

    if not all([subject, content, recipients_text]):
        flash('Заполните все поля', 'danger')
        return redirect(url_for('dashboard'))

    if '\n' in recipients_text:
        recipients = [r.strip() for r in recipients_text.split('\n') if r.strip()]
    else:
        recipients = [r.strip() for r in recipients_text.split(',') if r.strip()]

    if not recipients:
        flash('Список получателей пуст', 'danger')
        return redirect(url_for('dashboard'))

    delay = int(request.form.get('delay', 3))
    success_count, total, results, message = sender.send_bulk(recipients, subject, content, delay)

    for result in results:
        history = EmailHistory(
            user_id=current_user.id,
            subject=subject,
            recipient=result['email'],
            content_preview=content[:200],
            status='sent' if result['status'] == 'success' else 'failed',
            is_bulk=True
        )
        db.session.add(history)
    db.session.commit()

    flash(f'{message} Отправлено: {success_count}/{total}', 'info')
    return redirect(url_for('dashboard'))


@app.route('/test_connection')
def test_connection():
    success, message = sender.connect()
    return jsonify({'success': success, 'message': message})


with app.app_context():
    db.create_all()
    sender.connect()

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)