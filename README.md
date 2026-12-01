# Academic Finder

A phone-friendly page listing postdoc, instructor/lecturer and assistant professor positions in electrical
power engineering (power systems, renewables and offshore wind, power electronics, optimisation and control,
fuel cells and storage), from LinkedIn's public job listings in the Gulf, Egypt and Europe. A second side
links to LinkedIn post searches for openings announced only in posts.

- `index.html`: the page.
- `update_jobs.py`: fetches the positions (countries, search queries, position types and research areas are at the top of the file).
- `job_finder.py`: reads LinkedIn's public job listings.
- `.github/workflows/update.yml`: runs the update every morning and publishes the page with GitHub Pages.

To update right away: **Actions** tab → **Update jobs** → **Run workflow**.
