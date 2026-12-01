"""Get a Session: get_active_session() in a Workspace Notebook, key-pair authentication (JWT) locally.

Local authentication uses neither the OS keychain (keyring) nor a browser.
- Connection name: env var SNOWFLAKE_CONNECTION_NAME (default DETECTION_ML). account / user / role are read from
  the connection of the same name in connections.toml
- Role (optional): env var SNOWFLAKE_ROLE (e.g. DETECTION_ML_ROLE). If unset, the connection's role is used
- Private key: env var SNOWFLAKE_PRIVATE_KEY_FILE (default ~/.snowflake/rsa_key.p8). Register the public key on the user
"""

import os

from . import i18n

CONNECTION_NAME = os.environ.get("SNOWFLAKE_CONNECTION_NAME", "DETECTION_ML")
PRIVATE_KEY_FILE = os.path.expanduser(
    os.environ.get("SNOWFLAKE_PRIVATE_KEY_FILE", "~/.snowflake/rsa_key.p8")
)
DATABASE = "DETECTION_ML_STUDY"
WAREHOUSE = "DETECTION_ML_WH"


def local_connection_config():
    """Connection settings for local runs. Overrides the authentication method in connections.toml (OAuth / SSO) with JWT."""
    if not os.path.isfile(PRIVATE_KEY_FILE):
        raise FileNotFoundError(
            i18n.t(
                f"秘密鍵が見つかりません: {PRIVATE_KEY_FILE}。"
                "環境変数 SNOWFLAKE_PRIVATE_KEY_FILE で鍵ペア認証の秘密鍵を指定してください。"
                f"接続名は環境変数 SNOWFLAKE_CONNECTION_NAME で指定し（現在: {CONNECTION_NAME}）、"
                "同名の接続を connections.toml に定義してください（README の「認証」を参照）",
                f"Private key not found: {PRIVATE_KEY_FILE}. "
                "Set the key-pair authentication private key in the env var SNOWFLAKE_PRIVATE_KEY_FILE. "
                f"Specify the connection name in the env var SNOWFLAKE_CONNECTION_NAME (current: {CONNECTION_NAME}) "
                "and define a connection with that name in connections.toml (see \"Authentication\" in the README)",
            )
        )
    return {
        "connection_name": CONNECTION_NAME,
        "authenticator": "SNOWFLAKE_JWT",
        "private_key_file": PRIVATE_KEY_FILE,
        # Do not store tokens in the OS keychain
        "client_store_temporary_credential": False,
        "client_request_mfa_token": False,
    }


PARTICIPANT_ROLE = "DETECTION_ML_ROLE"


def role_warning(session) -> str | None:
    """A warning if the session does not run as the participant role, else None.

    Objects created under another role (typically ACCOUNTADMIN) are owned by it, and DETECTION_ML_ROLE cannot read them:
    the review app (owner's rights) and ML functions that do not use secondary roles then fail with "does not exist or not authorized".
    """
    role = (session.sql("SELECT CURRENT_ROLE()").collect()[0][0] or "").upper()
    if role == PARTICIPANT_ROLE:
        return None
    return i18n.t(
        f"注意: 現在のロールは {role} です。このハンズオンは {PARTICIPANT_ROLE} で実行してください。"
        f"別のロールで作った表・モデルなどはそのロールの所有になり、{PARTICIPANT_ROLE} で動くレビュー画面（Streamlit）や"
        "副ロールを使えない ML 関数から「存在しないか権限がない」と見えます。"
        f"すでに起きている場合は、管理者が setup/01_admin_setup.sql を再実行すると所有者が {PARTICIPANT_ROLE} に移ります。"
        f"ロールを切り替えるには session.use_role('{PARTICIPANT_ROLE}') を実行してください",
        f"Note: the current role is {role}. Run this hands-on as {PARTICIPANT_ROLE}. "
        f"Tables, models and other objects created under another role are owned by that role, so the review app (Streamlit, running as {PARTICIPANT_ROLE}) "
        "and ML functions that cannot use secondary roles see them as \"does not exist or not authorized\". "
        f"If this has already happened, the administrator re-runs setup/01_admin_setup.sql to move the ownership to {PARTICIPANT_ROLE}. "
        f"To switch the role, run session.use_role('{PARTICIPANT_ROLE}')",
    )


def get_session():
    from snowflake.snowpark import Session
    from snowflake.snowpark.context import get_active_session

    try:
        session = get_active_session()
    except Exception:  # noqa: BLE001 (the exception type varies outside a Workspace)
        session = Session.builder.configs(local_connection_config()).create()
        role = os.environ.get("SNOWFLAKE_ROLE")  # when switching to the practitioner role locally
        if role:
            session.use_role(role)
    session.use_warehouse(WAREHOUSE)
    session.use_database(DATABASE)
    warning = role_warning(session)
    if warning:
        print(warning)
    return session
