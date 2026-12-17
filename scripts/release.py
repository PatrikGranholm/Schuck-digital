"""Release the edition as version X.Y.Z: tag vX.Y.Z, a GitHub release with the TEI, the EPUBs and the source
tables, and the site deployed with the version on its Om page.

  python scripts/release.py 1.1.0 --dry-run    # checks, stamp, build, package; then the files are put back
  python scripts/release.py 1.1.0              # the release; asks before anything leaves this machine
  python scripts/release.py 1.1.0 --publish    # only the last step, if it failed after the tag was made

Versions (semantic): MAJOR for a change in what the TEI means or how it is structured, which breaks readers
of it; MINOR for new text, markup, register entries or reader features; PATCH for corrections.

Before a release:
  - the changes are listed under "## [Unreleased]" in CHANGELOG.md; they become the release notes
  - the release's inputs are committed: tei/, data/, web/, the scripts the site and the EPUBs are built with,
    CHANGELOG.md. Other files (notes, ground truth in progress, other scripts) may be uncommitted: they are not
    part of a release, and the release commit leaves them alone
  - on main; the tag must not exist yet

Steps:
  1. the checks above, and that X.Y.Z is newer than the version in VERSION
  2. VERSION becomes "X.Y.Z YYYY-MM-DD"; in CHANGELOG.md "## [Unreleased]" becomes "## [X.Y.Z] – YYYY-MM-DD",
     with an empty Unreleased section above it; every tei/*.xml gets the version in its header (editionStmt,
     publicationStmt) in place. The text is not regenerated: the TEI released is the TEI committed.
  3. scripts/build_site.py (site/ and the EPUBs), then dist/X.Y.Z/:
       schuck-digital-X.Y.Z-tei.zip       tei/*.xml, LICENSE, README.txt
       schuck-digital-X.Y.Z-sources.zip   data/sources/*.tsv and README.md, LICENSE
       schuck-digital-X.Y.Z-<vol>.epub    the eight volumes
       SHA256SUMS
  4. commit "Release X.Y.Z" (VERSION, CHANGELOG.md, tei/*.xml) and the annotated tag vX.Y.Z
  5. after a yes: git push origin main vX.Y.Z; gh release create, with the CHANGELOG section as its notes and
     dist/X.Y.Z/* as its files; scripts/deploy_pages.sh

--dry-run stops after 3 and restores VERSION, CHANGELOG.md and the TEI; site/ and dist/ keep the build.
"""
import argparse
import datetime
import hashlib
import os
import re
import subprocess
import sys
import zipfile

from common import GENERATED, REPO_URL, ROOT, SITE_URL, VOLUMES, release, tei_release_header

CHANGELOG = ROOT / "CHANGELOG.md"
VERSION = ROOT / "VERSION"
DIST = ROOT / "dist"
# what a release is made from: these must be committed
INPUTS = ["tei", "data", "web", "LICENSE", "README.md", "CHANGELOG.md", "VERSION", "scripts/common.py",
          "scripts/build_site.py", "scripts/to_epub.py", "scripts/concordance.py", "scripts/literature.py",
          "scripts/release.py", "scripts/deploy_pages.sh"]
UNRELEASED = "## [Unreleased]"


def git(*args, check=True, capture=True):
    r = subprocess.run(["git", *args], cwd=ROOT, text=True, capture_output=capture)
    if check and r.returncode:
        raise SystemExit(f"git {' '.join(args)} failed:\n{r.stderr.strip()}")
    return r.stdout.strip() if capture else ""


def tei_files():
    return sorted((ROOT / "tei").glob("*.xml"))


def vtuple(v):
    return tuple(int(x) for x in v.split("."))


def changelog_section(text, heading):
    """The body of the section that starts with heading, up to the next "## "."""
    i = text.index(heading) + len(heading)
    m = re.compile(r"^## ", re.M).search(text, i)
    return text[i:m.start() if m else len(text)].strip()


def check(version, dry):
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise SystemExit(f"{version}: not a version X.Y.Z")
    last, _ = release()
    if last and vtuple(version) <= vtuple(last):
        raise SystemExit(f"{version} is not newer than the last release, {last}")
    tag = f"v{version}"
    if git("tag", "-l", tag):
        raise SystemExit(f"the tag {tag} exists already")
    remote = subprocess.run(["git", "ls-remote", "--tags", "origin", tag], cwd=ROOT, text=True, capture_output=True)
    if remote.returncode:
        if not dry:
            raise SystemExit(f"cannot reach origin to check the tag:\n{remote.stderr.strip()}")
        print("note: origin not reachable; the tag is checked only locally")
    elif remote.stdout.strip():
        raise SystemExit(f"the tag {tag} exists on origin")
    branch = git("rev-parse", "--abbrev-ref", "HEAD")
    if branch != "main":
        raise SystemExit(f"on {branch}: release from main")
    dirty = git("status", "--porcelain", "--untracked-files=no", "--", *[p for p in INPUTS if (ROOT / p).exists()])
    if dirty:
        raise SystemExit(f"commit these first, they go into the release:\n{dirty}")
    if not CHANGELOG.exists() or UNRELEASED not in CHANGELOG.read_text():
        raise SystemExit(f"CHANGELOG.md has no '{UNRELEASED}' section")
    if not changelog_section(CHANGELOG.read_text(), UNRELEASED):
        raise SystemExit(f"nothing under '{UNRELEASED}' in CHANGELOG.md: list the changes first")


def stamp(version, date):
    """VERSION, the CHANGELOG heading and the TEI headers; returns the release notes."""
    VERSION.write_text(f"{version} {date}\n")
    text = CHANGELOG.read_text()
    notes = changelog_section(text, UNRELEASED)
    CHANGELOG.write_text(text.replace(UNRELEASED, f"{UNRELEASED}\n\n## [{version}] – {date}", 1))
    for f in tei_files():
        kind = "schuck" if f.name.startswith("schuck-") else f.stem
        edition, publication = tei_release_header(GENERATED.get(kind, ""))
        s = f.read_text(encoding="utf-8")
        end = s.index("</teiHeader>")
        head, rest = s[:end], s[end:]
        head = re.sub(r"<editionStmt>.*?</editionStmt>", "", head, flags=re.S)
        head, n = re.subn(r"<publicationStmt>.*?</publicationStmt>", lambda m: edition + publication, head, count=1, flags=re.S)
        if n != 1:
            raise SystemExit(f"{f.name}: no publicationStmt in the header")
        f.write_text(head + rest, encoding="utf-8")
    return notes


def readme(version, date):
    return f"""Schück digital, version {version} ({date})
{SITE_URL}

A digital edition of Henrik Schück, Kgl. Vitterhets historie och antikvitets akademien. Dess förhistoria och
historia, I–VIII (Stockholm 1932–1944).

  tei/schuck-<vol>.xml   the eight volumes in TEI P5: 1932 (I), 1933a (II), 1933b (III), 1935 (IV), 1936 (V),
                         1943a (VI), 1943b (VII), 1944 (VIII); the page images are referenced from the online
                         edition
  tei/register.xml       persons and places, with Wikidata and other identifiers where identified
  tei/literature.xml     the printed works Schück cites

Most of the text is uncorrected OCR and much of the markup is automatic; each volume's header
(editorialDecl) says how it was made. Cite by version: Schück digital, version {version} ({date}), {SITE_URL}

The edition is released under CC0 1.0; Schück's text is in the public domain. See LICENSE.
Changes: {REPO_URL}/blob/v{version}/CHANGELOG.md
"""


def package(version, date):
    out = DIST / version
    out.mkdir(parents=True, exist_ok=True)
    for f in out.iterdir():
        f.unlink()
    top = f"schuck-digital-{version}"

    def zip_(name, files, extra=()):
        with zipfile.ZipFile(out / name, "w", zipfile.ZIP_DEFLATED) as z:
            for f in files:
                z.write(f, f"{top}/{f.relative_to(ROOT)}")
            for arc, text in extra:
                z.writestr(f"{top}/{arc}", text)
    zip_(f"{top}-tei.zip", tei_files() + [ROOT / "LICENSE"], [("README.txt", readme(version, date))])
    src = ROOT / "data" / "sources"
    zip_(f"{top}-sources.zip", sorted(src.glob("*.tsv")) + [src / "README.md", ROOT / "LICENSE"])
    for vol in VOLUMES:
        ep = ROOT / "site" / "epub" / f"schuck-{vol}.epub"
        if not ep.exists():
            raise SystemExit(f"{ep} is missing: scripts/build_site.py did not make it")
        (out / f"{top}-{vol}.epub").write_bytes(ep.read_bytes())
    sums = [f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}" for f in sorted(out.iterdir())]
    (out / "SHA256SUMS").write_text("\n".join(sums) + "\n")
    for f in sorted(out.iterdir()):
        print(f"  {f.relative_to(ROOT)}  {f.stat().st_size / 1e6:.1f} MB")
    return out


def restore(first):
    """Undo stamp() after a dry run: the files were committed before it."""
    paths = ["CHANGELOG.md"] + [str(f.relative_to(ROOT)) for f in tei_files()]
    if first:
        VERSION.unlink(missing_ok=True)
    else:
        paths.append("VERSION")
    git("checkout", "--", *paths)


def publish(version, yes):
    tag, out = f"v{version}", DIST / version
    if not out.is_dir() or not git("tag", "-l", tag):
        raise SystemExit(f"no tag {tag} or no {out.relative_to(ROOT)}: run the release first")
    notes = changelog_section(CHANGELOG.read_text(), f"## [{version}]")
    files = sorted(str(f) for f in out.iterdir())
    print(f"\nTo publish {tag}:\n  git push origin main {tag}\n  gh release create {tag} ({len(files)} files)\n"
          f"  scripts/deploy_pages.sh")
    if not yes and input("Publish? [y/N] ").strip().lower() != "y":
        print(f"Not published. Later: python scripts/release.py {version} --publish")
        return
    git("push", "origin", "main", tag, capture=False)
    notes_file = out.parent / f"notes-{version}.md"
    notes_file.write_text(notes + f"\n\nCite by version: Schück digital, version {version} ({release()[1]}), {SITE_URL}\n")
    subprocess.run(["gh", "release", "create", tag, *files, "--title", f"Schück digital {version}",
                    "--notes-file", str(notes_file), "--verify-tag"], cwd=ROOT, check=True)
    subprocess.run([str(ROOT / "scripts" / "deploy_pages.sh")], cwd=ROOT, check=True, env={**os.environ, "PY": sys.executable})
    print(f"Released {tag}: {REPO_URL}/releases/tag/{tag}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("version")
    ap.add_argument("--dry-run", action="store_true", help="checks, stamp, build and package; then restore")
    ap.add_argument("--publish", action="store_true", help="only push, create the GitHub release and deploy")
    ap.add_argument("--yes", action="store_true", help="publish without asking")
    a = ap.parse_args()
    if a.publish:
        return publish(a.version, a.yes)
    check(a.version, a.dry_run)
    first = not VERSION.exists()
    date = datetime.date.today().isoformat()
    notes = stamp(a.version, date)
    try:
        subprocess.run([sys.executable, str(ROOT / "scripts" / "build_site.py")], cwd=ROOT, check=True)
        print(f"dist/{a.version}:")
        package(a.version, date)
    except BaseException:
        restore(first)
        raise
    if a.dry_run:
        restore(first)
        print(f"\nDry run: VERSION, CHANGELOG.md and the TEI are as before; site/ and dist/{a.version}/ hold the build."
              f"\nRelease notes:\n\n{notes}")
        return
    git("add", "VERSION", "CHANGELOG.md", *[str(f.relative_to(ROOT)) for f in tei_files()])
    git("commit", "-q", "-m", f"Release {a.version}")
    git("tag", "-a", f"v{a.version}", "-m", f"Schück digital {a.version}")
    print(f"Committed and tagged v{a.version} ({git('rev-parse', '--short', 'HEAD')})")
    publish(a.version, a.yes)


if __name__ == "__main__":
    main()
