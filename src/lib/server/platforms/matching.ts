export function normalizeMusicText(value: string): string {
	return value
		.normalize('NFKC')
		.toLowerCase()
		.replace(/[^\p{L}\p{M}\p{N}]+/gu, ' ')
		.trim();
}

const artistNames = (artist: string) =>
	artist
		.split(/\s*(?:,|&|;|\bfeat\.|\bft\.|\bfeaturing\b)\s*/i)
		.map(normalizeMusicText)
		.filter(Boolean);

/** Title tags that do not make it another recording. Live, remix, cover and the like stay. */
const SAME_RECORDING =
	/^(?:(?:feat\.|ft\.|featuring ).*|(?:\d{4} )?(?:digital(?:ly)? )?remaster(?:ed)?(?: version)?(?: \d{4})?|(?:single|album) version|original mix|from ["“].+)$/i;

/** The title without credits, remaster and soundtrack labels. */
function baseTitle(title: string, artists: string[]): string {
	const dropped = (tag: string) => {
		const credit = /^with (.+)$/i.exec(tag);
		// "(with Someone)" is a credit; "(With You)" is part of the name.
		if (credit) return artistNames(credit[1]).every((name) => artists.includes(name));
		return SAME_RECORDING.test(tag.trim());
	};
	let text = title.replace(/\s*[([]([^()[\]]*)[)\]]/g, (whole, tag) => (dropped(tag) ? '' : whole));
	let suffix: RegExpExecArray | null;
	while ((suffix = /^(.*\S)\s+[-–—]\s+(.+)$/.exec(text)) && dropped(suffix[2])) text = suffix[1];
	return text;
}

/** What to type into a music search: the lead artist and the title without its labels. */
export function recordingQuery(title: string, artist: string): string {
	const artists = artistNames(artist);
	return `${artists[0] ?? ''} ${normalizeMusicText(baseTitle(title, artists))}`.trim();
}

export function matchesRecording(
	title: string,
	artist: string,
	candidateTitle: unknown,
	candidateArtist: unknown
): boolean {
	if (typeof candidateTitle !== 'string' || typeof candidateArtist !== 'string') return false;

	const artists = artistNames(artist);
	const candidates = artistNames(candidateArtist);
	const credited = [...artists, ...candidates];
	const expectedTitle = normalizeMusicText(baseTitle(title, credited));
	const expectedArtist = normalizeMusicText(artist);
	return (
		expectedTitle !== '' &&
		expectedArtist !== '' &&
		expectedTitle !== 'unknown' &&
		expectedTitle !== 'unknown title' &&
		expectedArtist !== 'unknown' &&
		expectedArtist !== 'unknown artist' &&
		normalizeMusicText(baseTitle(candidateTitle, credited)) === expectedTitle &&
		// Services list a collaboration in full or under its lead artist alone.
		(normalizeMusicText(candidateArtist) === expectedArtist || candidates.includes(artists[0]))
	);
}
