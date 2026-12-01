# IsaiAlai Service (இசையலை)

The backend for **IsaiAlai**, a Tamil music streaming app. It is a FastAPI
service with a PostgreSQL database that powers the Flutter app for listeners
and the Super Admin Studio for admins.

## What it does

- **Tamil music catalog:** songs, albums, artists, Tamil heroes, movies (with
  cast and soundtrack), genres, moods and playlists. It mixes songs uploaded by
  the Super Admin with live Tamil songs, albums and charts from JioSaavn.
- **Discovery:** Tamil feed with paging, Trending, New Releases (JioSaavn
  weekly charts), search across songs, artists, albums and movies, artist and
  album pages, and lyrics.
- **8D spatial audio:** streams any song live through FFmpeg with a 360°
  surround orbit (slow, normal or fast). No extra copy is stored.
- **Accounts:** one login for listeners and Super Admins (the role decides
  where they go), sign-up, password reset, access and refresh tokens, and
  login lockout.
- **Your library:** liked songs, followed artists, downloads, listening
  history, your own playlists and settings, all saved per user.
- **Super Admin Studio:** dashboard, song uploads (Supabase storage or local
  files), catalog, albums, playlists, artists, genres, movies, trending order,
  featured playlists, users and reports.
- **App settings:** small settings the app reads at runtime, such as how often
  the Home header "door peek" animation plays.

## Built with

Python 3.12+, FastAPI, SQLAlchemy (async) with PostgreSQL, Pydantic v2, JWT,
Supabase Storage, the `saavnapi` JioSaavn library, and FFmpeg.
