import { getHistory } from '$lib/server/listening-history';
import { getRecentlyPlayed, getSpotifyAccess } from '$lib/server/spotify';
import { findYouTubeUrl } from '$lib/server/youtube-lookup';
import type { RequestHandler } from './$types';

const JSON_HEADERS = {
	'Content-Type': 'application/json',
	'Cache-Control': 'public, max-age=0, s-maxage=4'
};

export const GET: RequestHandler = async ({ url }) => {
	const rawLimit = url.searchParams.get('limit');
	const parsedLimit = rawLimit?.trim() ? Number(rawLimit) : NaN;
	const limit = Number.isFinite(parsedLimit)
		? Math.min(100, Math.max(1, Math.floor(parsedLimit)))
		: 50;

	const access = await getSpotifyAccess();
	if (access.state === 'missing') return new Response('[]', { headers: JSON_HEADERS });

	// Spotify lists every recent play, including those while nobody had this site open. Plays
	// recorded here are the fallback when Spotify refuses, for example before the
	// recently-played permission is granted.
	const history =
		(access.state === 'ready' ? await getRecentlyPlayed(access.accessToken, limit) : null) ??
		(await getHistory(access.userId, limit)).map((entry) => ({
			...entry,
			playedAt: entry.playedAt.toISOString()
		}));

	const enriched = await Promise.all(
		history.map(async (entry) => ({
			...entry,
			youtubeUrl: await findYouTubeUrl(entry.spotifyUrl)
		}))
	);

	return new Response(JSON.stringify(enriched), { headers: JSON_HEADERS });
};
