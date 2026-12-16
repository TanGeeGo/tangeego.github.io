# tangeego.github.io

Personal homepage of Shiqi Chen, built with Jekyll on the [al-folio](https://github.com/alshedivat/al-folio) theme (MIT).

- Publications: `_bibliography/papers.bib`. The `scholar-sync` workflow adds new Google Scholar papers every Monday
  (`scripts/scholar_sync.py`, skip list in `_data/scholar_ignore.yml`). You can also start it from the Actions tab.
- Deploy: every push to `master` builds the site and publishes it to the `gh-pages` branch (`.github/workflows/deploy.yml`).
- Local preview: `bundle install && bundle exec jekyll serve`.
