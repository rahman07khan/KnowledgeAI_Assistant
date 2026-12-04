import pytest
from app.security import token,decode,passwords
def test_token(): assert decode(token(12))==12
def test_invalid_token():
    with pytest.raises(Exception): decode('invalid')
def test_password():
    h=passwords.hash('example-password'); assert passwords.verify('example-password',h); assert not passwords.verify('wrong',h)
