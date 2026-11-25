# Release checklist

Releases follow [Semantic Versioning](https://semver.org/). Pushing a `vX.Y.Z`
tag, or a `vX.Y.Z-rc.N` release candidate, starts
[`release.yml`](../.github/workflows/release.yml). Publishing is outward
facing, so the maintainer pushes the tag by hand.

## Before the tag

- [ ] `main` CI and E2E are green for the commit you will tag.
- [ ] Dependency and image audits are clean: `uv audit`, `npm audit` and
      Trivy all run in CI.
- [ ] The version is the same in `backend/app/__init__.py`,
      `backend/pyproject.toml` and `frontend/package.json` (`npm version`).
      `uv lock` has been run. `tests/unit/test_version.py` enforces this.
- [ ] `CHANGELOG.md` has `## [X.Y.Z] - YYYY-MM-DD` above older releases
      and an empty `## [Unreleased]`.
- [ ] Migrations were applied to a copy of the previous release's database
      (upgrade path in [Deployment](DEPLOYMENT.md#upgrade)).
- [ ] Docs match the release: API, limitations, threat model, deployment.
- [ ] The production stack starts from the release images:
      `docker compose -f docker-compose.yml -f docker-compose.prod.yml config`
      succeeds, and `/api/v1/health` reports the new version.

## Tag

```bash
git switch main && git pull --ff-only
git tag -a vX.Y.Z -m "CodeSentinel X.Y.Z"
git push origin vX.Y.Z
```

The workflow:

1. runs CI and E2E again on the tag;
2. checks that the tag matches the project version and the CHANGELOG;
3. builds and pushes `ghcr.io/<owner>/codesentinel-backend` and
   `codesentinel-web` with build provenance;
4. generates a CycloneDX SBOM with Syft for each image;
5. signs each image digest with cosign (keyless) and attaches the SBOM as a
   signed attestation;
6. creates the GitHub release with the CHANGELOG section, the image digests
   and the SBOMs. A `-rc.N` tag creates a pre-release.

Keyless signing records the signature and the workflow identity, which
includes the repository name, in the public Sigstore transparency log. For a
private repository, decide whether that is acceptable before the first tag.
GHCR packages start private. Make them public or grant access to the people
who will deploy.

Dry run: tag `vX.Y.Z-rc.1` first and delete the pre-release afterwards if
it is not needed.

## Verify a release

Use the digests from the release notes. The certificate identity pins the
signature to this repository's release workflow and tag:

```bash
IMAGE=ghcr.io/yowis1907/codesentinel-backend@sha256:<digest>
IDENTITY=https://github.com/yowis1907/CodeSentinel/.github/workflows/release.yml@refs/tags/vX.Y.Z
ISSUER=https://token.actions.githubusercontent.com

cosign verify "$IMAGE" \
  --certificate-identity "$IDENTITY" --certificate-oidc-issuer "$ISSUER"
cosign verify-attestation "$IMAGE" --type cyclonedx \
  --certificate-identity "$IDENTITY" --certificate-oidc-issuer "$ISSUER" > /dev/null
docker buildx imagetools inspect "$IMAGE" --format '{{json .Provenance}}'
```

Repeat for `codesentinel-web`. Then set the verified digests in `.env` as
`CS_BACKEND_IMAGE` and `CS_WEB_IMAGE`.

## After the release

- [ ] Start the production stack from the published digests and run one scan.
- [ ] Add a new empty `## [Unreleased]` section if it is missing.
- [ ] Update `SECURITY.md` supported versions for a new minor or major line.
