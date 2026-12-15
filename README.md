# Secret Santa

A full-stack Flask and SQLite Secret Santa application.

## Features

- Account registration and password-based sign-in
- Organizer-controlled random Secret Santa draw
- No user is assigned to themselves
- Personal wishlist creation and removal
- Assigned Santa can view only their recipient's wishlist
- Responsive browser interface

## Run locally

```powershell
python -m pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:5000`.

By default, the first registered account becomes the organizer. Set
`SECRET_SANTA_ORGANIZER_USERNAME` to configure a specific drawer account.
The configured username must be registered before the draw starts.

## Test

```powershell
python -m pytest -q
```

## Deploy on Render

1. Push this project to GitHub.
2. In Render, choose **New > Blueprint** and connect the repository.
3. Render reads `render.yaml` and creates the web service.
4. In the service's Environment settings, change
   `SECRET_SANTA_ORGANIZER_USERNAME` to the username that should start the draw.
5. Deploy and open the generated `https://...onrender.com` URL.

`render.yaml` uses a persistent disk at `/var/data`, so the SQLite database survives
deploys and restarts. Render disks require a paid web service. If you use a free
service without the disk, the filesystem is ephemeral and user data will be reset.
