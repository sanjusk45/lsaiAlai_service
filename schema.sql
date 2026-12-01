-- SoundWave Tamil database schema (PostgreSQL).
-- Generated from app/models. The API creates these tables and indexes itself on
-- startup; this file is for reference or for creating them by hand.

-- artist_categories
CREATE TABLE artist_categories (
	id VARCHAR(40) NOT NULL, 
	name VARCHAR(80) NOT NULL, 
	slug VARCHAR(80) NOT NULL, 
	description TEXT NOT NULL, 
	sort_order INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (name), 
	UNIQUE (slug)
);

CREATE INDEX ix_artist_categories_order ON artist_categories (sort_order);

-- artists
CREATE TABLE artists (
	id VARCHAR(40) NOT NULL, 
	name VARCHAR(200) NOT NULL, 
	photo_url TEXT NOT NULL, 
	photo_path TEXT NOT NULL, 
	bio TEXT NOT NULL, 
	monthly_listeners INTEGER NOT NULL, 
	saavn_artist_id VARCHAR(60) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id)
);

CREATE INDEX ix_artists_name ON artists (name);

-- genres
CREATE TABLE genres (
	id VARCHAR(40) NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	color_value INTEGER NOT NULL, 
	is_mood BOOLEAN NOT NULL, 
	sort_order INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (name)
);

CREATE INDEX ix_genres_mood_order ON genres (is_mood, sort_order);

-- scan_logs
CREATE TABLE scan_logs (
	id VARCHAR(40) NOT NULL, 
	track_id VARCHAR(80), 
	track_title VARCHAR(300) NOT NULL, 
	scan_type VARCHAR(60) NOT NULL, 
	result VARCHAR(20) NOT NULL, 
	detail TEXT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id)
);

CREATE INDEX ix_scan_logs_created_at ON scan_logs (created_at);
CREATE INDEX ix_scan_logs_result_created ON scan_logs (result, created_at);
CREATE INDEX ix_scan_logs_track_id ON scan_logs (track_id);

-- trending_refreshes
CREATE TABLE trending_refreshes (
	category VARCHAR(120) NOT NULL, 
	window_days INTEGER NOT NULL, 
	refreshed_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (category)
);


-- users
CREATE TABLE users (
	id VARCHAR(40) NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	email VARCHAR(255) NOT NULL, 
	phone VARCHAR(30) NOT NULL, 
	password_hash VARCHAR(255) NOT NULL, 
	role VARCHAR(20) NOT NULL, 
	avatar_url TEXT NOT NULL, 
	bio TEXT NOT NULL, 
	is_banned BOOLEAN NOT NULL, 
	is_suspended BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	last_active_at TIMESTAMP WITH TIME ZONE, 
	super_admin_id VARCHAR(40), 
	PRIMARY KEY (id)
);

CREATE INDEX ix_users_created ON users (created_at);
CREATE UNIQUE INDEX ix_users_email ON users (email);
CREATE INDEX ix_users_phone ON users (phone);
CREATE INDEX ix_users_role_created ON users (role, created_at);
CREATE INDEX ix_users_super_admin_id ON users (super_admin_id);

-- activity_logs
CREATE TABLE activity_logs (
	id VARCHAR(40) NOT NULL, 
	user_id VARCHAR(40) NOT NULL, 
	action VARCHAR(300) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_activity_logs_user_created ON activity_logs (user_id, created_at);

-- albums
CREATE TABLE albums (
	id VARCHAR(40) NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	artist_name VARCHAR(300) NOT NULL, 
	artist_id VARCHAR(40), 
	cover_url TEXT NOT NULL, 
	cover_path TEXT NOT NULL, 
	release_year INTEGER, 
	label VARCHAR(200) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(artist_id) REFERENCES artists (id) ON DELETE SET NULL
);

CREATE INDEX ix_albums_artist_id ON albums (artist_id);
CREATE INDEX ix_albums_title ON albums (title);

-- artist_category_links
CREATE TABLE artist_category_links (
	id SERIAL NOT NULL, 
	artist_id VARCHAR(40) NOT NULL, 
	category_id VARCHAR(40) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (artist_id, category_id), 
	FOREIGN KEY(artist_id) REFERENCES artists (id) ON DELETE CASCADE, 
	FOREIGN KEY(category_id) REFERENCES artist_categories (id) ON DELETE CASCADE
);

CREATE INDEX ix_artist_category_links_category ON artist_category_links (category_id);

-- downloads
CREATE TABLE downloads (
	id SERIAL NOT NULL, 
	user_id VARCHAR(40) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	track_id VARCHAR(80) NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	artist VARCHAR(300) NOT NULL, 
	album VARCHAR(300) NOT NULL, 
	cover_url TEXT NOT NULL, 
	audio_url TEXT NOT NULL, 
	duration_seconds INTEGER NOT NULL, 
	source VARCHAR(40) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (user_id, track_id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_downloads_track_id ON downloads (track_id);
CREATE INDEX ix_downloads_user_created ON downloads (user_id, created_at);

-- followed_artists
CREATE TABLE followed_artists (
	id SERIAL NOT NULL, 
	user_id VARCHAR(40) NOT NULL, 
	artist_id VARCHAR(80) NOT NULL, 
	name VARCHAR(200) NOT NULL, 
	photo_url TEXT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (user_id, artist_id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_followed_artists_user_created ON followed_artists (user_id, created_at);

-- liked_songs
CREATE TABLE liked_songs (
	id SERIAL NOT NULL, 
	user_id VARCHAR(40) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	track_id VARCHAR(80) NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	artist VARCHAR(300) NOT NULL, 
	album VARCHAR(300) NOT NULL, 
	cover_url TEXT NOT NULL, 
	audio_url TEXT NOT NULL, 
	duration_seconds INTEGER NOT NULL, 
	source VARCHAR(40) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (user_id, track_id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_liked_songs_track_id ON liked_songs (track_id);
CREATE INDEX ix_liked_songs_user_created ON liked_songs (user_id, created_at);

-- login_attempts
CREATE TABLE login_attempts (
	id SERIAL NOT NULL, 
	identifier VARCHAR(255) NOT NULL, 
	user_id VARCHAR(40), 
	success BOOLEAN NOT NULL, 
	reason VARCHAR(60) NOT NULL, 
	via VARCHAR(20) NOT NULL, 
	ip_address VARCHAR(64) NOT NULL, 
	user_agent VARCHAR(300) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_login_attempts_identifier_created ON login_attempts (identifier, created_at);
CREATE INDEX ix_login_attempts_user_created ON login_attempts (user_id, created_at);

-- mood_genres
CREATE TABLE mood_genres (
	id SERIAL NOT NULL, 
	mood_id VARCHAR(40) NOT NULL, 
	genre_id VARCHAR(40) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (mood_id, genre_id), 
	FOREIGN KEY(mood_id) REFERENCES genres (id) ON DELETE CASCADE, 
	FOREIGN KEY(genre_id) REFERENCES genres (id) ON DELETE CASCADE
);

CREATE INDEX ix_mood_genres_mood_id ON mood_genres (mood_id);

-- password_reset_tokens
CREATE TABLE password_reset_tokens (
	id VARCHAR(40) NOT NULL, 
	user_id VARCHAR(40) NOT NULL, 
	token_hash VARCHAR(128) NOT NULL, 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	used BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	UNIQUE (token_hash)
);

CREATE INDEX ix_password_reset_tokens_user_id ON password_reset_tokens (user_id);

-- play_history
CREATE TABLE play_history (
	id SERIAL NOT NULL, 
	user_id VARCHAR(40) NOT NULL, 
	played_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	track_id VARCHAR(80) NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	artist VARCHAR(300) NOT NULL, 
	album VARCHAR(300) NOT NULL, 
	cover_url TEXT NOT NULL, 
	audio_url TEXT NOT NULL, 
	duration_seconds INTEGER NOT NULL, 
	source VARCHAR(40) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_play_history_played_at ON play_history (played_at);
CREATE INDEX ix_play_history_track_id ON play_history (track_id);
CREATE INDEX ix_play_history_track_played ON play_history (track_id, played_at);
CREATE INDEX ix_play_history_user_played ON play_history (user_id, played_at);

-- playlists
CREATE TABLE playlists (
	id VARCHAR(40) NOT NULL, 
	owner_id VARCHAR(40), 
	title VARCHAR(200) NOT NULL, 
	description TEXT NOT NULL, 
	cover_url TEXT NOT NULL, 
	is_official BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(owner_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_playlists_official_created ON playlists (is_official, created_at);
CREATE INDEX ix_playlists_owner_created ON playlists (owner_id, created_at);

-- refresh_tokens
CREATE TABLE refresh_tokens (
	id VARCHAR(40) NOT NULL, 
	user_id VARCHAR(40) NOT NULL, 
	token_hash VARCHAR(128) NOT NULL, 
	family_id VARCHAR(40) NOT NULL, 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	revoked_at TIMESTAMP WITH TIME ZONE, 
	replaced_by VARCHAR(40), 
	user_agent VARCHAR(300) NOT NULL, 
	ip_address VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	last_used_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	UNIQUE (token_hash)
);

CREATE INDEX ix_refresh_tokens_expires ON refresh_tokens (expires_at);
CREATE INDEX ix_refresh_tokens_family_id ON refresh_tokens (family_id);
CREATE INDEX ix_refresh_tokens_user_active ON refresh_tokens (user_id, revoked_at);

-- reports
CREATE TABLE reports (
	id VARCHAR(40) NOT NULL, 
	user_id VARCHAR(40), 
	reporter_name VARCHAR(120) NOT NULL, 
	track_id VARCHAR(80) NOT NULL, 
	track_title VARCHAR(300) NOT NULL, 
	type VARCHAR(60) NOT NULL, 
	message TEXT NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	resolved_by VARCHAR(40), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(resolved_by) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_reports_status_created ON reports (status, created_at);
CREATE INDEX ix_reports_track_id ON reports (track_id);

-- super_admins
CREATE TABLE super_admins (
	id VARCHAR(40) NOT NULL, 
	user_id VARCHAR(40) NOT NULL, 
	display_name VARCHAR(120) NOT NULL, 
	is_primary BOOLEAN NOT NULL, 
	can_manage_catalog BOOLEAN NOT NULL, 
	can_manage_users BOOLEAN NOT NULL, 
	can_manage_reports BOOLEAN NOT NULL, 
	created_by VARCHAR(40), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	last_login_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	UNIQUE (user_id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);


-- tracks
CREATE TABLE tracks (
	id VARCHAR(40) NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	artist VARCHAR(300) NOT NULL, 
	album VARCHAR(300) NOT NULL, 
	genre VARCHAR(120) NOT NULL, 
	duration_seconds INTEGER NOT NULL, 
	audio_url TEXT NOT NULL, 
	audio_path TEXT NOT NULL, 
	cover_url TEXT NOT NULL, 
	cover_path TEXT NOT NULL, 
	lyrics TEXT NOT NULL, 
	file_size_mb FLOAT NOT NULL, 
	play_count INTEGER NOT NULL, 
	uploaded_by VARCHAR(40), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(uploaded_by) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_tracks_album ON tracks (album);
CREATE INDEX ix_tracks_artist ON tracks (artist);
CREATE INDEX ix_tracks_created ON tracks (created_at);
CREATE INDEX ix_tracks_genre_plays ON tracks (genre, play_count);
CREATE INDEX ix_tracks_play_count ON tracks (play_count);
CREATE INDEX ix_tracks_title ON tracks (title);

-- trending_tracks
CREATE TABLE trending_tracks (
	id VARCHAR(40) NOT NULL, 
	category VARCHAR(120) NOT NULL, 
	rank INTEGER NOT NULL, 
	score FLOAT NOT NULL, 
	origin VARCHAR(10) NOT NULL, 
	is_pinned BOOLEAN NOT NULL, 
	added_by VARCHAR(40), 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	track_id VARCHAR(80) NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	artist VARCHAR(300) NOT NULL, 
	album VARCHAR(300) NOT NULL, 
	cover_url TEXT NOT NULL, 
	audio_url TEXT NOT NULL, 
	duration_seconds INTEGER NOT NULL, 
	source VARCHAR(40) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (category, track_id), 
	FOREIGN KEY(added_by) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_trending_category_rank ON trending_tracks (category, rank);
CREATE INDEX ix_trending_tracks_track_id ON trending_tracks (track_id);

-- user_settings
CREATE TABLE user_settings (
	user_id VARCHAR(40) NOT NULL, 
	audio_quality VARCHAR(20) NOT NULL, 
	wifi_only_downloads BOOLEAN NOT NULL, 
	explicit_content BOOLEAN NOT NULL, 
	push_notifications BOOLEAN NOT NULL, 
	volume FLOAT NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (user_id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);


-- featured_playlists
CREATE TABLE featured_playlists (
	id VARCHAR(40) NOT NULL, 
	playlist_id VARCHAR(40) NOT NULL, 
	position INTEGER NOT NULL, 
	starts_at TIMESTAMP WITH TIME ZONE, 
	ends_at TIMESTAMP WITH TIME ZONE, 
	created_by VARCHAR(40), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (playlist_id), 
	FOREIGN KEY(playlist_id) REFERENCES playlists (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_featured_playlists_position ON featured_playlists (position);

-- movies
CREATE TABLE movies (
	id VARCHAR(40) NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	release_year INTEGER, 
	release_date DATE, 
	language VARCHAR(40) NOT NULL, 
	genre VARCHAR(120) NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	director_name VARCHAR(200) NOT NULL, 
	music_director_name VARCHAR(200) NOT NULL, 
	production_house VARCHAR(200) NOT NULL, 
	poster_url TEXT NOT NULL, 
	backdrop_url TEXT NOT NULL, 
	synopsis TEXT NOT NULL, 
	runtime_minutes INTEGER, 
	saavn_album_id VARCHAR(40) NOT NULL, 
	album_id VARCHAR(40), 
	created_by VARCHAR(40), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(album_id) REFERENCES albums (id) ON DELETE SET NULL, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_movies_language_year ON movies (language, release_year);
CREATE INDEX ix_movies_status ON movies (status);
CREATE INDEX ix_movies_title ON movies (title);
CREATE INDEX ix_movies_year ON movies (release_year);

-- playlist_songs
CREATE TABLE playlist_songs (
	id SERIAL NOT NULL, 
	playlist_id VARCHAR(40) NOT NULL, 
	position INTEGER NOT NULL, 
	added_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	track_id VARCHAR(80) NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	artist VARCHAR(300) NOT NULL, 
	album VARCHAR(300) NOT NULL, 
	cover_url TEXT NOT NULL, 
	audio_url TEXT NOT NULL, 
	duration_seconds INTEGER NOT NULL, 
	source VARCHAR(40) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (playlist_id, track_id), 
	FOREIGN KEY(playlist_id) REFERENCES playlists (id) ON DELETE CASCADE
);

CREATE INDEX ix_playlist_songs_playlist_position ON playlist_songs (playlist_id, position);
CREATE INDEX ix_playlist_songs_track_id ON playlist_songs (track_id);

-- saved_playlists
CREATE TABLE saved_playlists (
	id SERIAL NOT NULL, 
	user_id VARCHAR(40) NOT NULL, 
	playlist_id VARCHAR(40) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (user_id, playlist_id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(playlist_id) REFERENCES playlists (id) ON DELETE CASCADE
);

CREATE INDEX ix_saved_playlists_playlist_id ON saved_playlists (playlist_id);
CREATE INDEX ix_saved_playlists_user_created ON saved_playlists (user_id, created_at);

-- movie_cast
CREATE TABLE movie_cast (
	id SERIAL NOT NULL, 
	movie_id VARCHAR(40) NOT NULL, 
	artist_id VARCHAR(40) NOT NULL, 
	role VARCHAR(30) NOT NULL, 
	character_name VARCHAR(120) NOT NULL, 
	position INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (movie_id, artist_id, role), 
	FOREIGN KEY(movie_id) REFERENCES movies (id) ON DELETE CASCADE, 
	FOREIGN KEY(artist_id) REFERENCES artists (id) ON DELETE CASCADE
);

CREATE INDEX ix_movie_cast_artist_role ON movie_cast (artist_id, role);
CREATE INDEX ix_movie_cast_movie_position ON movie_cast (movie_id, position);

-- movie_tracks
CREATE TABLE movie_tracks (
	id SERIAL NOT NULL, 
	movie_id VARCHAR(40) NOT NULL, 
	position INTEGER NOT NULL, 
	track_id VARCHAR(80) NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	artist VARCHAR(300) NOT NULL, 
	album VARCHAR(300) NOT NULL, 
	cover_url TEXT NOT NULL, 
	audio_url TEXT NOT NULL, 
	duration_seconds INTEGER NOT NULL, 
	source VARCHAR(40) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (movie_id, track_id), 
	FOREIGN KEY(movie_id) REFERENCES movies (id) ON DELETE CASCADE
);

CREATE INDEX ix_movie_tracks_movie_position ON movie_tracks (movie_id, position);
CREATE INDEX ix_movie_tracks_track_id ON movie_tracks (track_id);

-- users.super_admin_id -> super_admins (added after both tables exist)
ALTER TABLE users ADD CONSTRAINT fk_users_super_admin_id FOREIGN KEY(super_admin_id) REFERENCES super_admins (id) ON DELETE SET NULL;
