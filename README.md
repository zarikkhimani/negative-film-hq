# Negative Film HQ

Negative Film HQ turns 35mm film negatives into digital photos on Windows. If you already have a TIFF or JPEG scan of a negative, start with NegativeLab.

## Getting started

The download includes the code, tests, and startup scripts. Keep the app folders together. To install the programs, Python environments, and models you need, follow the [Windows setup guide](DEPENDENCIES.md).

1. **Scan the film.** FilmDesk saves each frame from a Canon MG8100 series scanner as a TIFF. [FilmDesk guide](ScanDesk/README.md)
2. **Convert a negative.** Double-click `Start NegativeLab.cmd` and open your scan. Choose FreeCCR or darktable's Negadoctor to make a positive TIFF. Try both to compare their results side by side. [NegativeLab guide](NegativeLab/README.md) · [FreeCCR source](FreeCCR/)
3. **Enlarge a photo (optional).** SwinIR doubles a photo's width and height. Run it from NegativeLab or on its own. [SwinIR guide](SwinIR/LOCAL_SETUP.md)

## Project files

This copy has its own Git history. Photos, scans, results, catalogs, settings, logs, and screenshots stay outside the repository. The icons and logos come directly from FreeCCR. [Artwork list](public-assets.json) · [Credits and licenses](THIRD_PARTY.md)

## Before sharing changes

To share a new file, list it in `publication-files.txt` and allow it in `.gitignore`. Stage your changes, then run the privacy check from the project folder.

```powershell
python tools/privacy_check.py
```

The check looks through staged files and past commits for private files, passwords, access keys, and personal details. It also flags names from your private `.privacy-identifiers.json` list. It can miss sensitive details, so review the changes yourself.

Commits use a generic author name and a placeholder email address. The repository address shows which GitHub account owns it. [Privacy review](PRIVACY_REVIEW.md)
