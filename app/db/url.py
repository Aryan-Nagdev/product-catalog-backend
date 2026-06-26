from urllib.parse import parse_qs, urlencode, urlparse, urlunparse


def prepare_asyncpg_url(database_url: str) -> tuple[str, dict]:
    """
    asyncpg does not accept libpq-style sslmode in the URL.
    Strip it and pass ssl=True via connect_args when required.
    """
    parsed = urlparse(database_url)
    query = parse_qs(parsed.query)
    sslmode = query.pop("sslmode", [None])[0]

    clean_query = urlencode({k: v[0] for k, v in query.items()})
    clean_url = urlunparse(parsed._replace(query=clean_query))

    connect_args: dict = {}
    if sslmode in ("require", "verify-ca", "verify-full"):
        connect_args["ssl"] = True

    return clean_url, connect_args
