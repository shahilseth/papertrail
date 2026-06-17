"""Reconstruct plain-text abstracts from OpenAlex's inverted-index format."""


def reconstruct_abstract(inverted_index):
    if not inverted_index:
        return None

    positions = {}
    for word, idxs in inverted_index.items():
        for idx in idxs:
            positions[idx] = word

    return " ".join(positions[i] for i in sorted(positions))
