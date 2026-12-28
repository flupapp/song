import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createClient } from '@libsql/client';
import { drizzle } from 'drizzle-orm/libsql';
import * as schema from '../src/lib/server/db/schema';
import { isAllowedOwner, resolveSpotifyOwner } from '../src/lib/server/owner';

test('signup requires the configured owner email', () => {
	assert.equal(isAllowedOwner('owner@example.com', undefined), false);
	assert.equal(isAllowedOwner('owner@example.com', ''), false);
	assert.equal(isAllowedOwner('other@example.com', 'owner@example.com'), false);
	assert.equal(isAllowedOwner('owner@example.com', 'owner@example.com'), true);
	assert.equal(isAllowedOwner('owner@example.com', 'Owner@Example.com'), true);
});

test('only an unambiguous linked Spotify owner is resolved', async () => {
	const client = createClient({ url: 'file::memory:' });
	try {
		await client.batch([
			'CREATE TABLE user (id TEXT PRIMARY KEY, email TEXT NOT NULL)',
			'CREATE TABLE account (id TEXT PRIMARY KEY, userId TEXT NOT NULL, providerId TEXT NOT NULL)',
			"INSERT INTO user VALUES ('owner', 'owner@example.com'), ('other', 'other@example.com')",
			"INSERT INTO account VALUES ('a', 'other', 'spotify'), ('b', 'owner', 'spotify')"
		]);
		const db = drizzle(client, { schema });
		assert.equal(await resolveSpotifyOwner(db, undefined), null);
		assert.equal(await resolveSpotifyOwner(db, 'missing@example.com'), null);
		assert.equal(await resolveSpotifyOwner(db, 'owner@example.com'), 'owner');
		assert.equal(await resolveSpotifyOwner(db, 'Owner@Example.com'), 'owner');
		await client.execute("INSERT INTO account VALUES ('c', 'owner', 'spotify')");
		assert.equal(await resolveSpotifyOwner(db, 'owner@example.com'), null);
	} finally {
		client.close();
	}
});
