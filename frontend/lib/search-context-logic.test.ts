import assert from "node:assert/strict";
import { test } from "node:test";

import {
  EMPTY_CONTEXT,
  deepestDivision,
  fromSavedPreferences,
  fromSearchParams,
  reduceSearchContext,
  regionFromLocale,
  sanitize,
  toSearchParams,
  type SearchContextState,
} from "./search-context-logic.ts";

const US = ["STATE"];
const FR = ["DEPARTMENT"];

test("US → Texas → Dallas", () => {
  let state = reduceSearchContext(EMPTY_CONTEXT, { type: "country", country: "us" });
  state = reduceSearchContext(state, { type: "division", level: "STATE", id: "tx-id", levels: US });
  state = reduceSearchContext(state, { type: "city", city: "dallas-id" });
  assert.equal(state.country, "US");
  assert.deepEqual(state.divisions, { STATE: "tx-id" });
  assert.equal(toSearchParams(state, US).toString(), "country=US&division=tx-id&city=dallas-id");
});

test("Cameroon → Douala needs no division", () => {
  let state = reduceSearchContext(EMPTY_CONTEXT, { type: "country", country: "CM" });
  state = reduceSearchContext(state, { type: "city", city: "douala-id" });
  assert.deepEqual(state.divisions, {});
  assert.equal(toSearchParams(state, []).toString(), "country=CM&city=douala-id");
});

test("France → Rhône → Lyon", () => {
  let state = reduceSearchContext(EMPTY_CONTEXT, { type: "country", country: "FR" });
  state = reduceSearchContext(state, { type: "division", level: "DEPARTMENT", id: "69", levels: FR });
  state = reduceSearchContext(state, { type: "city", city: "lyon-id" });
  assert.equal(deepestDivision(state, FR), "69");
});

test("changing country clears geography and matter jurisdiction but keeps area and kind", () => {
  let state = reduceSearchContext(EMPTY_CONTEXT, { type: "country", country: "US" });
  state = reduceSearchContext(state, { type: "division", level: "STATE", id: "tx", levels: US });
  state = reduceSearchContext(state, { type: "city", city: "dallas" });
  state = reduceSearchContext(state, { type: "matterJurisdiction", jurisdiction: "US-TX" });
  state = reduceSearchContext(state, { type: "practiceArea", practiceArea: "FAMILY_LAW" });
  state = reduceSearchContext(state, { type: "kind", kind: "firms" });

  state = reduceSearchContext(state, { type: "country", country: "CM" });

  assert.equal(state.country, "CM");
  assert.deepEqual(state.divisions, {});
  assert.equal(state.city, "");
  assert.equal(state.matterJurisdiction, "");
  assert.equal(state.practiceArea, "FAMILY_LAW");
  assert.equal(state.kind, "firms");
});

test("re-selecting the same country keeps the location", () => {
  const state = { ...EMPTY_CONTEXT, country: "FR", city: "lyon" };
  assert.equal(reduceSearchContext(state, { type: "country", country: "fr" }), state);
});

test("changing a division clears the city and deeper levels", () => {
  const levels = ["REGION", "DEPARTMENT"];
  let state: SearchContextState = {
    ...EMPTY_CONTEXT,
    country: "FR",
    divisions: { REGION: "ara", DEPARTMENT: "69" },
    city: "lyon",
  };
  state = reduceSearchContext(state, { type: "division", level: "REGION", id: "idf", levels });
  assert.deepEqual(state.divisions, { REGION: "idf" });
  assert.equal(state.city, "");
});

test("country-level search has only the country in the URL", () => {
  const state = reduceSearchContext(EMPTY_CONTEXT, { type: "country", country: "CM" });
  assert.equal(toSearchParams(state, []).toString(), "country=CM");
});

test("URL round trip and legacy specialization param", () => {
  const parsed = fromSearchParams(new URLSearchParams("country=fr&division=69&city=c1&specialization=TAX&kind=firms"));
  assert.deepEqual(parsed, {
    country: "fr",
    divisions: { PENDING: "69" },
    city: "c1",
    practiceArea: "TAX",
    kind: "firms",
  });
});

test("sanitize rejects malformed stored values", () => {
  const clean = sanitize({ country: "Cameroon", divisions: { "bad level": "x", STATE: "" }, kind: "admin" as never });
  assert.equal(clean.country, "");
  assert.deepEqual(clean.divisions, {});
  assert.equal(clean.kind, "all");
});

test("saved preferences map back to context", () => {
  assert.deepEqual(fromSavedPreferences({ country: "CM", city: "d", practice_area: "FAMILY_LAW", kind: "firms" }), {
    ...EMPTY_CONTEXT,
    country: "CM",
    city: "d",
    practiceArea: "FAMILY_LAW",
    kind: "firms",
  });
});

test("browser locale gives a suggested region only when present", () => {
  assert.equal(regionFromLocale("fr-CM"), "CM");
  assert.equal(regionFromLocale("en_US"), "US");
  assert.equal(regionFromLocale("fr"), "");
  assert.equal(regionFromLocale(undefined), "");
});
