"""Common Model Registry operations (register, alias, promote / rollback, batch inference)."""

from snowflake.ml.registry import Registry

try:  # imported as a package normally; as a flat module when submitted as an ML Job directory
    from . import i18n
except ImportError:
    import i18n

DB = "DETECTION_ML_STUDY"
SCHEMA = "MODELS"


def get_registry(session):
    return Registry(session=session, database_name=DB, schema_name=SCHEMA)


def log_challenger_registered(session, name, version, reason):
    _log(session, "REGISTER", name, None, version, "CHALLENGER", reason)


def log_model(
    session,
    model,
    name,
    version,
    sample_input,
    metrics=None,
    comment=None,
    alias=None,
    pip_requirements=None,
):
    """Register a scikit-learn-compatible model for WAREHOUSE. Attach alias if given."""
    reg = get_registry(session)
    mv = reg.log_model(
        model,
        model_name=name,
        version_name=version,
        sample_input_data=sample_input,
        metrics=metrics or {},
        comment=comment,
        target_platforms=["WAREHOUSE"],
        pip_requirements=pip_requirements,
    )
    if alias:
        set_alias(session, name, version, alias)
    return mv


def _log(session, action, name, frm, to, alias, reason):
    session.sql(
        f"INSERT INTO {DB}.MONITORING.PROMOTION_LOG(ACTION, MODEL_NAME, FROM_VERSION, TO_VERSION, ALIAS, REASON) "
        "SELECT ?, ?, ?, ?, ?, ?",
        params=[action, name, frm, to, alias, reason],
    ).collect()


def alias_version(session, name, alias):
    """Name of the version the alias points to (None if there is none)."""
    rows = session.sql(f"SHOW VERSIONS IN MODEL {DB}.{SCHEMA}.{name}").collect()
    for r in rows:
        d = r.as_dict()
        if alias.upper() in parse_aliases(d.get("aliases")):
            return d["name"]
    return None


def parse_aliases(raw):
    """Turn the aliases column of SHOW VERSIONS (a JSON array string) into an upper-case list, for exact-match comparison."""
    import json

    try:
        return [str(a).upper() for a in json.loads(raw or "[]")]
    except (TypeError, ValueError):
        return []


def next_version_name(existing, prefix="V"):
    """Return the next sequential version name from existing ones (V1, V2 -> V3). Derived names such as V2_NOHITL are ignored."""
    import re

    nums = [
        int(m.group(1))
        for v in existing
        if (m := re.fullmatch(rf"{prefix}(\d+)", str(v).upper()))
    ]
    return f"{prefix}{max(nums, default=0) + 1}"


def list_versions(session, name):
    return [
        r.as_dict()["name"]
        for r in session.sql(f"SHOW VERSIONS IN MODEL {DB}.{SCHEMA}.{name}").collect()
    ]


def holds_alias(session, name, version, alias="PRODUCTION"):
    return alias_version(session, name, alias) == version or (
        (alias_version(session, name, alias) or "").upper() == version.upper()
    )


def _user_aliases(session, name, version):
    """User-defined aliases attached to version (excluding DEFAULT / FIRST / LAST)."""
    import json

    for r in session.sql(f"SHOW VERSIONS IN MODEL {DB}.{SCHEMA}.{name}").collect():
        d = r.as_dict()
        if d["name"].upper() == version.upper():
            return [
                a
                for a in json.loads(d.get("aliases") or "[]")
                if a.upper() not in ("FIRST", "LAST", "DEFAULT")
            ]
    return []


def set_alias(session, name, version, alias):
    """Attach alias to version. A version can hold only one alias, so any other alias on it is removed."""
    cur = alias_version(session, name, alias)
    if cur == version:
        return cur
    if any(a.upper() != alias.upper() for a in _user_aliases(session, name, version)):
        session.sql(
            f"ALTER MODEL {DB}.{SCHEMA}.{name} VERSION {version} UNSET ALIAS"
        ).collect()
    if cur:
        session.sql(
            f"ALTER MODEL {DB}.{SCHEMA}.{name} VERSION {cur} UNSET ALIAS"
        ).collect()
    session.sql(
        f"ALTER MODEL {DB}.{SCHEMA}.{name} VERSION {version} SET ALIAS = {alias}"
    ).collect()
    return cur


def promote(session, name, version, reason, alias="PRODUCTION"):
    prev = set_alias(session, name, version, alias)
    _log(session, "PROMOTE", name, prev, version, alias, reason)
    return prev


def rollback(session, name, to_version, reason, alias="PRODUCTION"):
    prev = set_alias(session, name, to_version, alias)
    _log(session, "ROLLBACK", name, prev, to_version, alias, reason)
    return prev


def score(session, name, version_or_alias, sf_df, proba_col="output_feature_1"):
    """Run inference on a Snowpark DataFrame with mv.run and return a Snowpark DataFrame with a SCORE column."""
    mv = get_registry(session).get_model(name).version(version_or_alias)
    out = mv.run(sf_df, function_name="predict_proba")
    q = f'"{proba_col}"'
    return out.with_column_renamed(q, "SCORE") if q in out.columns else out


def has_version(session, name, version):
    reg = get_registry(session)
    models = reg.show_models()  # an empty Registry returns a DataFrame with no columns
    if "name" not in models.columns or name.upper() not in [
        m.upper() for m in models["name"].tolist()
    ]:
        return False
    return version.upper() in [
        v.version_name.upper() for v in reg.get_model(name).versions()
    ]


def log_or_replace(
    session,
    model,
    name,
    version,
    sample_input,
    replace=False,
    allow_drop=False,
    **kwargs,
):
    """Idempotent registration that is safe to re-run.

    - If version does not exist, register it.
    - If it exists and replace=False, return the existing version as is (other versions are untouched).
    - If replace=True, delete only that version and register it again. A version holding PRODUCTION is
      refused (this prevents the production model from being swapped without a promotion record). Dropping the
      whole model when it is the only version happens only with allow_drop=True. Before deletion, if the version
      is the default, another version becomes the default; attached aliases are removed and re-attached after
      registration. The whole model is not dropped otherwise.
    Returns: (ModelVersion, whether it was actually registered)
    """
    reg = get_registry(session)
    if not has_version(session, name, version):
        return log_model(session, model, name, version, sample_input, **kwargs), True
    m = reg.get_model(name)
    if not replace:
        return m.version(version), False
    if holds_alias(session, name, version, "PRODUCTION"):
        raise ValueError(
            i18n.t(
                f"{name} {version} は PRODUCTION のため置き換えない。新しい版名（{next_version_name(list_versions(session, name))}）で登録すること",
                f"{name} {version} holds PRODUCTION and is not replaced. "
                f"Register under a new version name ({next_version_name(list_versions(session, name))}) instead",
            )
        )
    others = [
        v.version_name
        for v in m.versions()
        if v.version_name.upper() != version.upper()
    ]
    rows = session.sql(f"SHOW VERSIONS IN MODEL {DB}.{SCHEMA}.{name}").collect()
    aliases = []
    for r in rows:
        d = r.as_dict()
        if d["name"].upper() == version.upper():
            import json

            aliases = [
                a
                for a in json.loads(d.get("aliases") or "[]")
                if a.upper() not in ("FIRST", "LAST", "DEFAULT")
            ]
    if not others:
        if not allow_drop:
            raise ValueError(
                i18n.t(
                    f"{name} は {version} だけのため、置き換えにはモデルの DROP が必要。allow_drop=True で明示すること",
                    f"{name} has only {version}, so replacing it requires dropping the model. "
                    "Pass allow_drop=True to confirm",
                )
            )
        session.sql(f"DROP MODEL IF EXISTS {DB}.{SCHEMA}.{name}").collect()
    else:
        if m.default.version_name.upper() == version.upper():
            m.default = others[0]
        for a in aliases:
            session.sql(
                f"ALTER MODEL {DB}.{SCHEMA}.{name} VERSION {version} UNSET ALIAS"
            ).collect()
        m.delete_version(version)
    mv = log_model(session, model, name, version, sample_input, **kwargs)
    for a in aliases:
        set_alias(session, name, version, a)
    return mv, True
