import test from "node:test";
import assert from "node:assert/strict";
import {cardPage, pageNumbers, defaultSize, sizes} from "../docs/card-pages.js";

test("the default is 10 cards and out-of-range requests use the nearest page", () => {
    assert.equal(defaultSize, 10);
    assert.deepEqual(sizes, [10, 20, 30, 50, 100]);
    assert.deepEqual(cardPage([], 2, 50).rows, []);
    const groups = [{cards: Array.from({length:51}, (_, i) => i)}];
    assert.equal(cardPage(groups, 0, 50).page, 1);
    const last = cardPage(groups, 200, 50);
    assert.deepEqual([last.page, last.pages, last.start, last.end], [2, 2, 50, 51]);
    assert.deepEqual(last.rows, [{rank:1, cards:[50]}]);
});

test("each card appears once in order and keeps its full-list rank across page breaks", () => {
    const groups = [9, 1, 39, 117, 34].map((count, i) => ({
        label: "pair" + i, cards: Array.from({length:count}, (_, j) => [i, j])
    }));
    const expected = groups.flatMap(g => g.cards);
    for (const size of sizes) {
        const cards = [];
        for (let page = 1; page <= Math.ceil(expected.length / size); page++) {
            const data = cardPage(groups, page, size);
            const visible = data.rows.flatMap(row => row.cards);
            assert.equal(data.pages, Math.ceil(expected.length / size));
            assert.equal(visible.length, Math.min(size, expected.length - cards.length));
            for (const row of data.rows) {
                assert.ok(row.cards.length);
                assert.equal(row.label, "pair" + (row.rank - 1));
                assert.ok(row.cards.every(([i]) => i + 1 === row.rank));
            }
            cards.push(...visible);
        }
        assert.deepEqual(cards, expected);
    }
});

test("page links include the current page, neighbors and both ends without repeats", () => {
    assert.deepEqual(pageNumbers(2, 3), [1, 2, 3]);
    assert.deepEqual(pageNumbers(52, 100), [1, 50, 51, 52, 53, 54, 100]);
    assert.deepEqual(pageNumbers(100, 100), [1, 96, 97, 98, 99, 100]);
});
