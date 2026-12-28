import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { after, test } from 'node:test';

const { mock } = createRequire(import.meta.url)('bun:test') as {
	mock: { module: (name: string, factory: () => unknown) => void; restore: () => void };
};
let spotifyLimit: number | undefined;
let databaseLimit: number | undefined;
let fallback = false;
mock.module('$lib/server/spotify', () => ({
	getSpotifyAccess: async () => ({ state: 'ready', userId: 'owner', accessToken: 'token' }),
	getRecentlyPlayed: async (_token: string, limit: number) => {
		spotifyLimit = limit;
		return fallback ? null : [];
	}
}));
mock.module('$lib/server/listening-history', () => ({
	getHistory: async (_userId: string, limit: number) => {
		databaseLimit = limit;
		return [];
	}
}));
mock.module('$lib/server/youtube-lookup', () => ({ findYouTubeUrl: async () => null }));
after(() => mock.restore());

// Load the route after installing its test-only dependency replacements.
const { GET } = await import('../src/routes/api/history/+server');
for (const [raw, expected] of [
	['-1', 1],
	['0', 1],
	['abc', 50],
	['1000', 100],
	[null, 50],
	['2.9', 2],
	['12garbage', 50]
] as const) {
	for (const useFallback of [false, true]) {
		test(`limit ${raw ?? 'missing'} with ${useFallback ? 'database fallback' : 'Spotify'}`, async () => {
			fallback = useFallback;
			spotifyLimit = undefined;
			databaseLimit = undefined;
			const url = new URL('https://example.test/api/history');
			if (raw !== null) url.searchParams.set('limit', raw);
			const response = await GET({ url } as Parameters<typeof GET>[0]);
			assert.equal(response.status, 200);
			assert.equal(spotifyLimit, expected);
			assert.equal(databaseLimit, useFallback ? expected : undefined);
		});
	}
}
