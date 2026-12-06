"""Owner-operated FYERS OAuth. Credentials stay in local process memory."""
import getpass
import hmac
import re
import secrets
import urllib.parse

LOGIN="https://api-t1.fyers.in/api/v3/generate-authcode"
TOKEN="https://api-t1.fyers.in/api/v3/validate-authcode"
REDIRECT="https://trade.fyers.in/api-login/redirect-uri/index.html"

class AuthError(Exception):
    """Fixed diagnostics only, never include provider body or credentials."""

def valid_app_id(app_id):
    return isinstance(app_id,str) and re.fullmatch(r"[A-Za-z0-9]{5,32}-[0-9]{3}",app_id) is not None

def login_url(app_id,state):
    if not valid_app_id(app_id) or not isinstance(state,str) or not re.fullmatch(r"[A-Za-z0-9_-]{32,128}",state):
        raise AuthError("INVALID_LOGIN_CONFIGURATION")
    return LOGIN+"?"+urllib.parse.urlencode({"client_id":app_id,"redirect_uri":REDIRECT,"response_type":"code","state":state})

def parse_callback(callback,state):
    if not isinstance(callback,str) or len(callback)>16384 or any(c.isspace() for c in callback):
        raise AuthError("INVALID_CALLBACK")
    try:
        u=urllib.parse.urlsplit(callback)
        expected=urllib.parse.urlsplit(REDIRECT)
        if (u.scheme,u.netloc,u.path)!=(expected.scheme,expected.netloc,expected.path) or u.fragment:
            raise ValueError()
        q=urllib.parse.parse_qs(u.query,keep_blank_values=True,max_num_fields=20,strict_parsing=True)
        if len(q.get("state",[]))!=1 or not hmac.compare_digest(q["state"][0].encode(),state.encode()):
            raise AuthError("STATE_MISMATCH")
        if "error" in q or len(q.get("auth_code",[]))!=1:
            raise ValueError()
        code=q["auth_code"][0]
        if not 1<=len(code)<=8192 or any(c.isspace() for c in code):
            raise ValueError()
        return code
    except AuthError:
        raise
    except (ValueError,TypeError,UnicodeError):
        raise AuthError("INVALID_CALLBACK") from None

def exchange(app_id,secret,code,session_factory=None):
    if not valid_app_id(app_id) or not all(isinstance(v,str) and 0<len(v)<=8192 and not any(c.isspace() for c in v) for v in (secret,code)):
        raise AuthError("INVALID_AUTH_INPUT")
    if session_factory is None:
        try:
            from fyers_apiv3.fyersModel import SessionModel
            session_factory=SessionModel
        except ImportError:
            raise AuthError("FYERS_SDK_UNAVAILABLE") from None
    try:
        session=session_factory(client_id=app_id,secret_key=secret,redirect_uri=REDIRECT,response_type="code",grant_type="authorization_code")
        session.set_token(code)
        payload=session.generate_token()
    except Exception:
        raise AuthError("FYERS_SDK_TOKEN_REQUEST_FAILED") from None
    token=payload.get("access_token") if isinstance(payload,dict) else None
    if not isinstance(payload,dict) or payload.get("s")!="ok" or payload.get("code")!=200 or not isinstance(token,str) or not 1<=len(token)<=8192 or any(c.isspace() for c in token):
        error_code=payload.get("code") if isinstance(payload,dict) else None
        if type(error_code) is int and -9999<=error_code<=9999:
            raise AuthError("TOKEN_NOT_ISSUED_CODE_"+str(error_code))
        raise AuthError("TOKEN_NOT_ISSUED")
    return token

def authorize_interactive(app_id):
    state=secrets.token_urlsafe(32)
    print("Open this official FYERS login link in your own browser:")
    print(login_url(app_id,state))
    print("After login, copy the complete redirect URL into the hidden local prompt. Do not share it.")
    callback=getpass.getpass("FYERS redirect URL: ").strip()
    code=parse_callback(callback,state)
    secret=getpass.getpass("FYERS App Secret (local only): ").strip()
    return exchange(app_id,secret,code)
