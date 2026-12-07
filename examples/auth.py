def authentication(session):
    return bool(session.get("active"))
