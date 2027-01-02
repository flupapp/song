import assert from 'node:assert/strict';
import { afterEach, test } from 'node:test';
import { youtube, youtubeMusic } from '../src/lib/server/platforms/youtube';

const VIDEO_ID = 'dQw4w9WgXcQ';
const NOTICE = 'Service has been shutdown';
const realFetch = globalThis.fetch;
const realError = console.error;

afterEach(() => {
	globalThis.fetch = realFetch;
	console.error = realError;
});

const piped = () =>
	Response.json({
		items: [{ url: `/watch?v=${VIDEO_ID}`, title: 'Title', uploaderName: 'Artist' }]
	});
const oembed = () => Response.json({ title: 'Title', author_name: 'Artist' });

/** Routes every request through `respond`; anything it leaves unanswered is a 404. */
function stubNetwork(respond: (url: URL) => Response | undefined) {
	const hosts: string[] = [];
	const logs: string[] = [];
	globalThis.fetch = (async (input: string | URL | Request) => {
		const url = new URL(String(input));
		hosts.push(url.host);
		return respond(url) ?? new Response(null, { status: 404 });
	}) as typeof fetch;
	console.error = (...args: unknown[]) => {
		logs.push(args.map(String).join(' '));
	};
	return { hosts, logs };
}

for (const [provider, filter, videoUrl] of [
	[youtube, 'videos', `https://www.youtube.com/watch?v=${VIDEO_ID}`],
	[youtubeMusic, 'music_songs', `https://music.youtube.com/watch?v=${VIDEO_ID}`]
] as const) {
	test(`${provider.name} moves on from a Piped instance that answers 200 with text`, async () => {
		const { hosts } = stubNetwork((url) => {
			if (url.pathname === '/oembed') return oembed();
			if (url.host === 'pipedapi.kavin.rocks') return new Response(NOTICE);
			if (url.host === 'pipedapi.adminforge.de') {
				assert.equal(url.searchParams.get('filter'), filter);
				return piped();
			}
		});

		assert.equal((await provider.search('Title', 'Artist'))?.url, videoUrl);
		assert.ok(!hosts.includes('pipedapi.in.projectsegfau.lt'));
	});
}

const malformedPiped = () =>
	Response.json({
		items: [{ url: `/watch?v=${VIDEO_ID}`, title: 'Title', uploaderName: 42 }]
	});
const invidious = () => Response.json([{ videoId: VIDEO_ID, title: 'Title', author: 'Artist' }]);
const directHtml = () =>
	new Response(
		`"videoRenderer":{"videoId":"${VIDEO_ID}","title":{"runs":[{"text":"Title"}]},"ownerText":{"runs":[{"text":"Artist - Topic"}]}}`
	);

test('youtube skips a Piped row with a non-string uploaderName and still finds the video on Invidious', async () => {
	const { hosts } = stubNetwork((url) => {
		if (url.pathname === '/oembed') return oembed();
		if (url.host === 'pipedapi.kavin.rocks') return malformedPiped();
		if (url.host === 'inv.nadeko.net') return invidious();
	});

	assert.equal(
		(await youtube.search('Title', 'Artist'))?.url,
		`https://www.youtube.com/watch?v=${VIDEO_ID}`
	);
	assert.ok(hosts.includes('inv.nadeko.net'));
});

test('youtubeMusic skips a Piped row with a non-string uploaderName and still finds the video in direct HTML', async () => {
	const { hosts } = stubNetwork((url) => {
		if (url.pathname === '/oembed') return oembed();
		if (url.host === 'pipedapi.kavin.rocks') return malformedPiped();
		if (url.host === 'www.youtube.com' && url.pathname === '/results') return directHtml();
	});

	assert.equal(
		(await youtubeMusic.search('Title', 'Artist'))?.url,
		`https://music.youtube.com/watch?v=${VIDEO_ID}`
	);
	assert.ok(hosts.includes('www.youtube.com'));
});

test('runs the Invidious fallback and logs no body when every Piped instance fails', async () => {
	const { logs } = stubNetwork((url) => {
		if (url.pathname === '/oembed') return oembed();
		if (url.host === 'pipedapi.kavin.rocks') return new Response(NOTICE);
		if (url.host === 'pipedapi.adminforge.de') return Response.json({ error: NOTICE });
		if (url.host === 'inv.nadeko.net') {
			return Response.json([{ videoId: VIDEO_ID, title: 'Title', author: 'Artist' }]);
		}
	});

	const result = await youtube.search('Title', 'Artist');

	assert.equal(result?.url, `https://www.youtube.com/watch?v=${VIDEO_ID}`);
	assert.equal(logs.length, 1);
	assert.match(logs[0], /YouTube Piped search failed/);
	assert.doesNotMatch(logs[0], /Service/);
});

test('youtubeMusic still tries direct HTML when every Piped instance fails', async () => {
	const { hosts } = stubNetwork((url) => {
		if (url.host.startsWith('pipedapi.')) return new Response(NOTICE);
	});

	assert.equal(await youtubeMusic.search('Title', 'Artist'), null);
	assert.equal(hosts.at(-1), 'www.youtube.com');
});
