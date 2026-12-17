# tangeego.github.io

Personal homepage of Shiqi Chen, built with Jekyll on the [al-folio](https://github.com/alshedivat/al-folio) theme (MIT).

- **Publications**: `_bibliography/papers.bib`. The `scholar-sync` workflow runs every Monday (or by hand from the
  Actions tab). `scripts/scholar_sync.py` adds new Google Scholar papers and co-first (`*` on Scholar) marks.
  `scripts/cv_sync.py` then adds newly published ones to the CV. Skip lists are in `_data/scholar_ignore.yml`.
- **CV**: the LaTeX source is in `cv/` (Awesome-CV, compile with xelatex). Every deploy compiles it to
  `/assets/pdf/Chenshiqi_CV.pdf`, linked by the CV icon on the about page. Edit `cv/resume/*.tex` and push to update.
- **Gallery**: the photo list is `_data/gallery.yml` (with optional `location`), and thumbnails are in `assets/img/*/thumbs/`.
- **Deploy**: every push to `master` builds the site and publishes it to `gh-pages` (`.github/workflows/deploy.yml`).
- **Local preview**: `bundle install && bundle exec jekyll serve`. For the CV: `cd cv && latexmk -xelatex resume.tex`.
