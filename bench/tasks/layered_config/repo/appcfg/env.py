def read_env(env):
    parsed = {}
    if "APP_HOST" in env:
        parsed["host"] = env["APP_HOST"]
    if "APP_PORT" in env:
        parsed["port"] = int(env["APP_PORT"])
    return parsed
