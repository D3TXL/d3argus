import pickle
import ssl

import httpx
import jwt
import requests
import yaml


def loaders(data, token, key):
    # ruleid: d3a-python-yaml-unsafe-load
    yaml.load(data, Loader=yaml.Loader)
    # ruleid: d3a-python-yaml-unsafe-load
    yaml.unsafe_load(data)
    # ok: d3a-python-yaml-unsafe-load
    yaml.load(data, Loader=yaml.SafeLoader)
    # ok: d3a-python-yaml-unsafe-load
    yaml.safe_load(data)

    # ruleid: d3a-python-pickle-load
    pickle.loads(data)

    # ruleid: d3a-python-tls-verification-disabled
    requests.get("https://example.com", verify=False)
    # ruleid: d3a-python-tls-verification-disabled
    httpx.post("https://example.com", verify=False)
    # ruleid: d3a-python-tls-verification-disabled
    ssl._create_unverified_context()
    # ok: d3a-python-tls-verification-disabled
    requests.get("https://example.com", timeout=5)

    # ruleid: d3a-python-jwt-signature-not-verified
    jwt.decode(token, options={"verify_signature": False})
    # ok: d3a-python-jwt-signature-not-verified
    jwt.decode(token, key, algorithms=["HS256"])
