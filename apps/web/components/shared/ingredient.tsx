import Image from "next/image";
import { PlantIcon } from "@phosphor-icons/react";

// First match wins, so "minyak ikan" is an oil and "telur ayam" is an egg.
const pictures: [file: string, words: RegExp][] = [
  ["oil", /\b(minyak|oil)\b/i],
  ["flour", /\b(tepung|terigu|flour)\b/i],
  ["milk", /\b(susu|milk)\b/i],
  ["eggs", /\b(telur|telor|eggs?)\b/i],
  ["tofu", /\b(tahu|tempe|tofu|tempeh)\b/i],
  ["chicken", /\b(ayam|chicken)\b/i],
  ["beef", /\b(sapi|beef)\b/i],
  ["fish", /\b(ikan|fish)\b/i],
  ["rice", /\b(beras|nasi|padi|rice)\b/i],
  ["spices", /\b(cabai|cabe|bawang|chil+i(es)?|onions?|garlic|shallots?)\b/i],
  ["fruit", /\b(buah|pisang|jeruk|fruits?|bananas?|oranges?)\b/i],
  [
    "vegetables",
    /\b(sayur(an|-sayuran)?|kubis|kol|wortel|buncis|vegetables?|cabbages?|carrots?)\b/i,
  ],
];

/**
 * A picture for recognising an ingredient at a glance. It is matched on the
 * name alone; anything unrecognised gets a neutral icon, never a wrong food.
 */
export function IngredientThumb({
  name,
  size = 44,
}: {
  name: string;
  size?: number;
}) {
  const file = pictures.find(([, words]) => words.test(name))?.[0];
  return (
    <span
      className="thumb"
      style={{ width: size, height: size }}
      aria-hidden="true"
    >
      {file ? (
        <Image
          src={`/ingredients/${file}.webp`}
          alt=""
          width={size}
          height={size}
        />
      ) : (
        <PlantIcon size={size * 0.5} />
      )}
    </span>
  );
}

export function IngredientName({
  name,
  size = 40,
}: {
  name: string;
  size?: number;
}) {
  return (
    <span className="ingredient">
      <IngredientThumb name={name} size={size} />
      {name}
    </span>
  );
}
