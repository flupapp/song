import assert from 'node:assert/strict';
import { test } from 'node:test';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createClient } from '@libsql/client';
import { drizzle } from 'drizzle-orm/libsql';
import * as schema from '../src/lib/server/db/schema';
import { persistRecording } from '../src/lib/server/persist-recording';

test('independent first lookups converge on one recording and its links', async () => {
	const directory = mkdtempSync(join(tmpdir(), 'song-race-'));
	const url = `file:${join(directory, 'test.db')}`;
	const first = createClient({ url });
	const second = createClient({ url });
	try {
		await first.execute('PRAGMA journal_mode = WAL');
		await first.batch([
			'CREATE TABLE songs (id TEXT PRIMARY KEY, title TEXT NOT NULL, artist_name TEXT NOT NULL, thumbnail_url TEXT, type TEXT NOT NULL, page_url TEXT, matching_version INTEGER, created_at INTEGER, updated_at INTEGER)',
			'CREATE TABLE platform_links (id TEXT PRIMARY KEY, song_id TEXT NOT NULL, platform TEXT NOT NULL, url TEXT NOT NULL, native_app_uri_mobile TEXT, native_app_uri_desktop TEXT, entity_id TEXT)',
			'CREATE TABLE url_lookups (url TEXT PRIMARY KEY, song_id TEXT NOT NULL, created_at INTEGER)'
		]);
		const clients = [first, second].map((client) => drizzle(client, { schema }));
		let arrived = 0;
		const { promise: barrier, resolve: release } = Promise.withResolvers<void>();
		const lookup = async (db: (typeof clients)[number]) => {
			assert.equal(await db.query.songs.findFirst(), undefined);
			if (++arrived === 2) release();
			await barrier;
			await persistRecording(
				db,
				'source-123',
				{ id: 'source-123', title: 'Title', artistName: 'Artist', type: 'song' },
				[{ songId: 'source-123', platform: 'source', url: 'https://source/123' }],
				[{ songId: 'source-123', url: 'https://source/123' }],
				false
			);
			return (await db.query.songs.findFirst())?.id;
		};
		assert.deepEqual(await Promise.all(clients.map(lookup)), ['source-123', 'source-123']);
		assert.equal((await clients[0].select().from(schema.songs)).length, 1);
		assert.equal(
			(await clients[0].select().from(schema.platformLinks))[0].url,
			'https://source/123'
		);
		assert.equal((await clients[0].select().from(schema.urlLookups))[0].songId, 'source-123');
	} finally {
		first.close();
		second.close();
		rmSync(directory, { recursive: true, force: true });
	}
});
