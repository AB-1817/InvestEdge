"""Test-only helpers: sign Supabase-style JWTs with a throwaway RSA key. Not imported by app code."""
import time as _time

import jwt as _jwt
from cryptography.hazmat.primitives.asymmetric import rsa

TEST_SUPABASE_URL = "https://test.supabase.co"
TEST_ISS = TEST_SUPABASE_URL + "/auth/v1"
TEST_USER_ID = "11111111-1111-1111-1111-111111111111"
_RSA = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def make_token(sub=TEST_USER_ID, admin=False, exp_in=3600, aud="authenticated", iss=TEST_ISS, key=None,
               alg="RS256", extra=None):
    claims = {"sub": sub, "aud": aud, "iss": iss, "exp": int(_time.time()) + exp_in, "email": "u@example.test",
              "app_metadata": {"role": "admin"} if admin else {}, **(extra or {})}
    return _jwt.encode(claims, key or _RSA, algorithm=alg)
