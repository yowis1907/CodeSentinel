import pytest

from app.ingestion.errors import InvalidRepositoryUrlError
from app.ingestion.url import parse_github_url


@pytest.mark.parametrize(
    ("url", "owner", "name"),
    [
        ("https://github.com/octo/repo", "octo", "repo"),
        ("https://github.com/octo/repo/", "octo", "repo"),
        ("https://github.com/octo/repo.git", "octo", "repo"),
        ("  https://github.com/Octo-Cat/my.repo_name-2  ", "Octo-Cat", "my.repo_name-2"),
        ("https://GITHUB.com/octo/repo", "octo", "repo"),
    ],
)
def test_valid_urls(url: str, owner: str, name: str) -> None:
    ref = parse_github_url(url)
    assert (ref.owner, ref.name) == (owner, name)


@pytest.mark.parametrize(
    "url",
    [
        "",
        "http://github.com/octo/repo",  # not https
        "git@github.com:octo/repo.git",  # ssh
        "file:///etc/passwd",
        "https://gitlab.com/octo/repo",
        "https://github.com.evil.com/octo/repo",  # lookalike host
        "https://evil.com/github.com/octo/repo",
        "https://user:pass@github.com/octo/repo",  # credentials
        "https://github.com:8443/octo/repo",  # port
        "https://169.254.169.254/latest/meta-data",  # SSRF target
        "https://github.com/octo",  # missing repo
        "https://github.com/octo/repo/tree/main",  # extra path
        "https://github.com/octo/repo?x=1",
        "https://github.com/octo/repo#readme",
        "https://github.com/-octo/repo",  # leading hyphen
        "https://github.com/oc--to/repo",  # double hyphen
        "https://github.com/octo/..",
        "https://github.com/../repo",
        "https://github.com/octo/re%2Fpo",  # encoded slash
        "https://github.com/octo/re po",
        "https://github.com/oc\nto/repo",  # control character inside
        "https://github.com/" + "a" * 40 + "/repo",  # owner too long
        "https://github.com/octo/" + "r" * 101,
        "https://github.com/octo/" + "r" * 300,  # URL too long
    ],
)
def test_invalid_urls_are_rejected(url: str) -> None:
    with pytest.raises(InvalidRepositoryUrlError):
        parse_github_url(url)
