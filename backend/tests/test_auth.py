from fastapi.testclient import TestClient
from uuid import uuid4
import app.main as main


def test_password_auth_register_login_and_me():
    client = TestClient(main.app)
    email = f'auth-flow-{uuid4().hex}@example.com'
    created = client.post('/api/auth/register', json={'name': 'Auth Test', 'email': email, 'password': 'SecurePass123!'})
    assert created.status_code == 201
    login = client.post('/api/auth/login', json={'email': email, 'password': 'SecurePass123!'})
    assert login.status_code == 200
    token = login.json()['access_token']
    me = client.get('/api/auth/me', headers={'Authorization': f'Bearer {token}'})
    assert me.status_code == 200
    assert me.json()['user']['email'] == email
    assert client.post('/api/auth/login', json={'email': email, 'password': 'not-the-password'}).status_code == 401
