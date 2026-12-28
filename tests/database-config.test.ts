import assert from 'node:assert/strict';
import { test } from 'node:test';
import { databaseCredentials } from '../src/lib/server/db/config';

const production = { DATABASE_URL: 'production-url', DATABASE_AUTH_TOKEN: 'production-token' };
const preview = {
	PREVIEW_DATABASE_URL: 'preview-url',
	PREVIEW_DATABASE_AUTH_TOKEN: 'preview-token'
};

test('preview never falls back to production credentials', () => {
	assert.throws(() => databaseCredentials({ DATABASE_ENVIRONMENT: 'preview', ...production }));
	assert.throws(() =>
		databaseCredentials({
			DATABASE_ENVIRONMENT: 'preview',
			...production,
			PREVIEW_DATABASE_URL: 'preview-url'
		})
	);
	assert.deepEqual(
		databaseCredentials({
			DATABASE_ENVIRONMENT: 'preview',
			VERCEL_ENV: 'preview',
			...production,
			...preview
		}),
		{ url: 'preview-url', authToken: 'preview-token' }
	);
});

test('requires an environment and rejects a conflicting Vercel environment', () => {
	assert.throws(() => databaseCredentials(production));
	assert.throws(() =>
		databaseCredentials({
			DATABASE_ENVIRONMENT: 'production',
			VERCEL_ENV: 'preview',
			...production
		})
	);
	assert.deepEqual(
		databaseCredentials({
			DATABASE_ENVIRONMENT: 'production',
			VERCEL_ENV: 'production',
			...production
		}),
		{ url: 'production-url', authToken: 'production-token' }
	);
	assert.deepEqual(databaseCredentials({ DATABASE_ENVIRONMENT: 'local', ...production }), {
		url: 'production-url',
		authToken: 'production-token'
	});
});
