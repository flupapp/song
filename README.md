# flup·song

![A music link branching to multiple listening services](assets/readme/hero.svg)

Paste a song or album link to find it on other music services, then share one page with the available links.

**[Get started](#run-locally)** · **[API reference](API.md)**

## What it does

- Resolves a music URL into a page with the release details and matching service links.
- Offers a JSON lookup endpoint for integrations. Matches depend on provider availability and may not be found on every service.
- Connects a Spotify account for now playing, recent listening, a transparent overlay and song requests.

## Run locally

You need [Bun](https://bun.sh/), a libSQL/Turso database with its URL and authentication token, and network access to the music services. Spotify app credentials are needed for Spotify sign-in and playback features.

1. Install dependencies:

   ```sh
   bun install
   ```

2. Create a `.env` file in the project root and set these values:

   ```dotenv
   DATABASE_ENVIRONMENT=local
   DATABASE_URL=your-database-url
   DATABASE_AUTH_TOKEN=your-database-token
   BETTER_AUTH_URL=http://localhost:5173
   BETTER_AUTH_SECRET=your-generated-secret
   SPOTIFY_CLIENT_ID=your-spotify-client-id
   SPOTIFY_CLIENT_SECRET=your-spotify-client-secret
   ALLOWED_EMAIL=your-spotify-account-email
   ```

   Use a strong random value for `BETTER_AUTH_SECRET`. Set `ALLOWED_EMAIL` to the email address of the Spotify account that owns this deployment before deploying. Without it, new signups are rejected and public Spotify access and API-key requests cannot resolve an owner. If more than one Spotify account is linked to that user, owner resolution also fails closed. For Spotify sign-in, register `http://localhost:5173/api/auth/callback/spotify` as a redirect URI in your Spotify app. Spotify may have its own restrictions on redirect URIs and account access.

3. Create the schema for a **new** database, then start the app:

   ```sh
   bun --env-file=.env run db:push
   bun run dev
   ```

4. Open [localhost:5173](http://localhost:5173), paste a music link, and select **Search**. Open a returned service link or share the result page. Results depend on upstream services and matching metadata.

### Updating an existing database

Before deploying the matching update, apply [`migrations/0001_matching_version.sql`](migrations/0001_matching_version.sql) once to the existing database. Existing share links keep their IDs; their platform matches are refreshed the next time they are opened. For a new development database, `bun run db:push` creates the current schema, so no separate migration is needed.

### Vercel database isolation

Before deploying this change, configure the database variables for the Vercel project. Missing or mismatched settings stop the application rather than falling back to another environment. For the flup deployment, Infisical is the source (`prod` for Vercel Production, `staging` for Preview) and values reach Vercel by secret sync, not by hand; your own copy can use the project's **Settings → Environment Variables**.

1. Create a separate libSQL/Turso database for previews and a token restricted to that database. Do not copy production data or reuse a production token.
2. Scope `DATABASE_ENVIRONMENT=production`, the production `DATABASE_URL`, and the production `DATABASE_AUTH_TOKEN` to **Production** only. Remove Preview and Development targets from the production credentials.
3. Scope `DATABASE_ENVIRONMENT=preview`, `PREVIEW_DATABASE_URL`, and `PREVIEW_DATABASE_AUTH_TOKEN` to **Preview** only, using the new database and its token. `DATABASE_URL` and `DATABASE_AUTH_TOKEN` are never used by Preview.
4. Ensure Vercel's system environment variables are exposed so `VERCEL_ENV` is available. The app rejects a mismatch between it and `DATABASE_ENVIRONMENT`. For local development use `DATABASE_ENVIRONMENT=local` with separate local credentials.
5. For a **new, empty preview database**, run `bun --env-file=<preview-env-file> run db:push` locally using a private env file containing the preview credentials as `DATABASE_URL` and `DATABASE_AUTH_TOKEN`. Verify the URL is the preview database before running the command; `db:push` changes the selected database. Do not use this command to initialize or alter production. For an existing preview database, apply the tracked SQL migrations appropriate to its current schema instead.
6. Redeploy a preview after saving the variables. Create a harmless test recording through that preview and confirm it is present in the preview database and absent from production; then verify the existing production deployment still works. Do not put credentials in the repository or PR.

These steps must be completed by the deployment owner; this code change does not create databases or alter Vercel settings.

## Spotify and sharing

Sign in from **Dashboard** to connect Spotify. The dashboard shows playback and requests; **Now playing** and **History** display listening information, and `/overlay` provides a transparent now-playing view. Playback and queue features depend on Spotify permissions and the connected account.

Set `NOW_PLAYING_API_KEY` to enable the dashboard's copyable overlay and request URLs. These URLs contain the key: treat them as credentials. The current playback and history APIs are publicly accessible, so only connect an account whose listening activity you intend to share.

## API

`GET /api/lookup?url=…` returns release metadata and the available matching links. See the [API reference](API.md) for the response format and errors.

## Third-party notices

Licenses of the third-party code and fonts shipped with the app are in [static/third-party-notices.txt](static/third-party-notices.txt), also served at `/third-party-notices.txt`.

## License

[MIT](LICENSE)
