import assert from 'node:assert/strict';
import { test } from 'node:test';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { createClient } from '@libsql/client';
import { drizzle } from 'drizzle-orm/libsql';
import * as schema from '../src/lib/server/db/schema';
import { retryMissingMatches } from '../src/lib/server/retry-matches';
import type { PlatformProvider } from '../src/lib/server/platforms/types';

const { mock } = createRequire(import.meta.url)('bun:test') as {
	mock: { module: (name: string, factory: () => unknown) => void; restore: () => void };
};

test('a later lookup recovers a provider that failed on the initial lookup', async () => {
	const directory = mkdtempSync(join(tmpdir(), 'song-lookup-retry-'));
	const client = createClient({ url: `file:${join(directory, 'test.db')}` });
	try {
		await client.batch([
			'CREATE TABLE songs (id TEXT PRIMARY KEY, title TEXT NOT NULL, artist_name TEXT NOT NULL, thumbnail_url TEXT, type TEXT NOT NULL, page_url TEXT, matching_version INTEGER, created_at INTEGER, updated_at INTEGER)',
			'CREATE TABLE platform_links (id TEXT PRIMARY KEY, song_id TEXT NOT NULL, platform TEXT NOT NULL, url TEXT NOT NULL, native_app_uri_mobile TEXT, native_app_uri_desktop TEXT, entity_id TEXT)',
			'CREATE TABLE url_lookups (url TEXT PRIMARY KEY, song_id TEXT NOT NULL, created_at INTEGER)'
		]);
		const db = drizzle(client, { schema });
		let attempts = 0;
		const providers: PlatformProvider[] = [
			{
				name: 'spotify',
				parseUrl: async () => ({
					title: 'Title',
					artistName: 'Artist',
					thumbnailUrl: null,
					type: 'song',
					sourcePlatform: 'spotify'
				}),
				search: async () => null
			},
			{
				name: 'other',
				parseUrl: async () => null,
				search: async () => {
					attempts++;
					return attempts === 1 ? null : { platform: 'other', url: 'https://other/123' };
				}
			}
		];
		mock.module(fileURLToPath(new URL('../src/lib/server/db/index.ts', import.meta.url)), () => ({
			db
		}));
		mock.module(
			fileURLToPath(new URL('../src/lib/server/platforms/index.ts', import.meta.url)),
			() => ({
				providers
			})
		);
		// The lookup module must load after its database and providers are replaced.
		const { lookupSong } = await import('../src/lib/server/lookup');
		const initial = await lookupSong('https://open.spotify.com/track/123');
		assert.deepEqual(
			initial.platforms.map((link) => link.platform),
			['spotify']
		);
		await db.update(schema.songs).set({ updatedAt: new Date(0) });
		const recovered = await lookupSong('https://open.spotify.com/track/123');
		assert.equal(recovered.id, initial.id);
		assert.deepEqual(recovered.platforms.map((link) => link.platform).sort(), ['other', 'spotify']);
		assert.equal(attempts, 2);
	} finally {
		mock.restore();
		client.close();
		rmSync(directory, { recursive: true, force: true });
	}
});

test('retries missing providers at bounded intervals without losing the recording or links', async () => {
	const directory = mkdtempSync(join(tmpdir(), 'song-retry-'));
	const client = createClient({ url: `file:${join(directory, 'test.db')}` });
	try {
		await client.batch([
			'CREATE TABLE songs (id TEXT PRIMARY KEY, title TEXT NOT NULL, artist_name TEXT NOT NULL, thumbnail_url TEXT, type TEXT NOT NULL, page_url TEXT, matching_version INTEGER, created_at INTEGER, updated_at INTEGER)',
			'CREATE TABLE platform_links (id TEXT PRIMARY KEY, song_id TEXT NOT NULL, platform TEXT NOT NULL, url TEXT NOT NULL, native_app_uri_mobile TEXT, native_app_uri_desktop TEXT, entity_id TEXT)',
			'CREATE TABLE url_lookups (url TEXT PRIMARY KEY, song_id TEXT NOT NULL, created_at INTEGER)',
			"INSERT INTO songs VALUES ('source-123', 'Title', 'Artist', NULL, 'song', '/share', 2, 0, 0)",
			"INSERT INTO platform_links VALUES ('original', 'source-123', 'source', 'https://source/123', NULL, NULL, NULL)"
		]);
		const db = drizzle(client, { schema });
		let attempts = 0;
		const provider: PlatformProvider = {
			name: 'other',
			parseUrl: async () => null,
			search: async () => {
				attempts++;
				return attempts === 1 ? null : { platform: 'other', url: 'https://other/123' };
			}
		};
		const retry = async (hour: number) => {
			const song = (await db.query.songs.findFirst())!;
			const links = await db.select().from(schema.platformLinks);
			return retryMissingMatches(
				db,
				song,
				links,
				[provider],
				(url) => url,
				new Date(hour * 3600000)
			);
		};
		assert.equal(await retry(6), false);
		assert.equal(await retry(7), false);
		assert.equal(attempts, 1);
		assert.equal(await retry(12), true);
		assert.equal(attempts, 2);
		assert.equal(await retry(18), false);
		const song = (await db.query.songs.findFirst())!;
		assert.equal(song.id, 'source-123');
		assert.equal(song.pageUrl, '/share');
		assert.equal(song.matchingVersion, 2);
		const links = await db.select().from(schema.platformLinks);
		assert.deepEqual(links.map((link) => link.url).sort(), [
			'https://other/123',
			'https://source/123'
		]);
		assert.equal((await db.query.urlLookups.findFirst())?.songId, 'source-123');
	} finally {
		client.close();
		rmSync(directory, { recursive: true, force: true });
	}
});
