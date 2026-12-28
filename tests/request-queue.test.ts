import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { after, test } from 'node:test';

const { mock } = createRequire(import.meta.url)('bun:test') as {
	mock: { module: (name: string, factory: () => unknown) => void; restore: () => void };
};

let session: { user: { id: string; name: string } } | null = null;
let tokenArguments: unknown;
let queueStatus = 204;
let queueCalls = 0;
let logs: unknown[][] = [];
const originalFetch = globalThis.fetch;
const originalError = console.error;

mock.module('$env/dynamic/private', () => ({
	env: { NOW_PLAYING_API_KEY: 'test-key', ALLOWED_EMAIL: 'owner@example.com' }
}));
mock.module('$lib/auth', () => ({
	auth: {
		api: {
			getSession: async () => session,
			getAccessToken: async (args: unknown) => {
				tokenArguments = args;
				return { accessToken: 'test-token' };
			}
		}
	}
}));
mock.module('$lib/server/db', () => ({
	db: {
		select: () => ({
			from: () => ({
				innerJoin: () => ({ where: () => ({ limit: async () => [{ userId: 'owner' }] }) })
			})
		}),
		insert: () => ({
			values: (values: Record<string, unknown>) => ({
				returning: async () => [{ id: 'request', status: 'pending', ...values }]
			})
		}),
		update: () => ({ set: () => ({ where: async () => {} }) })
	}
}));
mock.module('$lib/server/lookup', () => ({
	lookupSong: async () => ({
		title: 'Track',
		artistName: 'Artist',
		thumbnailUrl: null,
		platforms: [{ platform: 'spotify', url: 'https://open.spotify.com/track/123' }]
	})
}));
mock.module('$lib/server/platforms', () => ({ providers: [] }));
mock.module('$lib/server/youtube-lookup', () => ({ findYouTubeUrl: async () => null }));

globalThis.fetch = async () => {
	queueCalls++;
	return new Response(null, { status: queueStatus });
};
console.error = (...args) => logs.push(args);
after(() => {
	globalThis.fetch = originalFetch;
	console.error = originalError;
	mock.restore();
});

// Load the route after installing its test-only dependency replacements.
const { POST } = await import('../src/routes/api/requests/+server');

for (const mode of ['key', 'session', 'failure'] as const) {
	test(`${mode} request queues when possible`, async () => {
		session = mode === 'session' ? { user: { id: 'owner', name: 'Owner' } } : null;
		queueStatus = mode === 'failure' ? 503 : 204;
		queueCalls = 0;
		logs = [];
		const url = new URL(
			`https://example.test/api/requests${mode === 'session' ? '' : '?key=test-key'}`
		);
		const request = new Request(url, {
			method: 'POST',
			body: JSON.stringify({ url: 'https://source/track' })
		});
		const response = await POST({ request, url } as Parameters<typeof POST>[0]);
		assert.equal(response.status, 201);
		assert.equal((await response.json()).status, mode === 'failure' ? 'pending' : 'queued');
		assert.equal(queueCalls, 1);
		assert.deepEqual(tokenArguments, { body: { providerId: 'spotify', userId: 'owner' } });
		if (mode === 'failure') {
			assert.ok(logs.length > 0);
			assert.doesNotMatch(JSON.stringify(logs), /test-token|test-key/);
		}
	});
}
