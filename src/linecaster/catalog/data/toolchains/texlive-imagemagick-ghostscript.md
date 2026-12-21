# texlive-imagemagick-ghostscript

What renders a LaTeX formula as an image: `pdflatex` (a formula as a PDF) and ImageMagick's `magick`, which reads the
PDF through Ghostscript (`gs`). The scorer `omnidocbench-cdm-suite` requires it: the suite's CDM renders both formulas of
a pair and compares the images.

- **What it installs.** Two parts, each in a folder of its own:
  - `conda`: ImageMagick 7.1.2-31, Ghostscript 10.08.0 and Perl 5.44 from conda-forge with everything they link
    (about 130 packages for each platform), unpacked by micromamba 2.10.0. Perl is there for TeX Live's installer.
  - `texlive`: TeX Live 2025 from its frozen repository (`historic/systems/texlive/2025/tlnet-final`, which stopped
    changing when TeX Live 2026 came out), the scheme `scheme-infraonly` and 16 packages with what they depend on
    (57 in all): pdfLaTeX with `geometry`, `booktabs`, `multirow`, `amsmath`, `amsfonts`, `upgreek` (in the package
    `was`), `xcolor`, and `CJK` with the Arphic fonts (`cjk`, `arphic`) for formulas with CJK text. A full TeX Live
    is not needed.
- **Sizes.** About 300 MB are downloaded (conda packages 185 MB, TeX Live 86 MB, micromamba's package 9 MB) and
  850 MB installed (conda 650 MB, TeX Live 220 MB); the downloads are deleted when it is installed. On a fast
  connection the installation takes under a minute.
- **What it needs on the machine.** Linux on aarch64 or x86_64 with glibc 2.28 or later, `/bin/sh` and `tar`; no
  root, no compiler, no conda, no TeX. The network only while it is installed.
- **What is trusted.** Every conda package and micromamba itself by the SHA-256 in the entry; TeX Live's installer
  and its package database by the SHA-512 the repository publishes, in the entry; every TeX Live package by the
  SHA-512 the database holds for it. linecaster downloads and checks each file itself, and both installers then
  work on local files without the network. conda-forge and the TeX Live mirrors are where the files come from, not
  what is trusted.
- **Both platforms are pinned to the same releases** of ImageMagick, Ghostscript and TeX Live; a few libraries
  below them differ in their patch level between the platforms, as conda-forge built them.
- **How to update the pins.** A changed entry is another hash: it installs beside the old one, and every scorer
  that requires it becomes another scorer, so update only for a reason and say so in the changelog.
  - *The conda part:* with micromamba, solve once for each platform and take every package's URL and SHA-256 from
    the result, in its order: `CONDA_OVERRIDE_GLIBC=2.28 micromamba create --dry-run --json --platform
    linux-aarch64 --override-channels --strict-channel-priority -c conda-forge -p /tmp/x imagemagick=<version>
    ghostscript=<version> perl` (and `--platform linux-64`); the list is `actions.LINK`. micromamba's own URL and
    SHA-256 are those of its conda-forge package
    (`conda.anaconda.org/conda-forge/<subdir>/micromamba-<version>.tar.bz2`, the SHA-256 the channel's index states);
    only its `bin/micromamba` is taken from it. Its GitHub release files are not pinned: a release's files can be
    uploaded again under the same name.
  - *The TeX Live part:* only the repository of a finished year is frozen (the current year's changes daily and is
    never pinned). Take `install-tl-unx.tar.gz.sha512` and `tlpkg/texlive.tlpdb.sha512` from its `tlnet-final`
    folder; the three mirrors of the entry hold the same files.
  - Then the programs' version patterns (`provides`), `linecaster catalog index`, `linecaster toolchains install`
    on both platforms, and the tests of what requires it.
