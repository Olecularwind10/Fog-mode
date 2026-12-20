const stationImageModules = import.meta.glob(
  "../../../station img/*.{jpg,jpeg,png,webp,JPG,JPEG,PNG,WEBP}",
  { eager: true, import: "default" }
);
const stationMapModules = import.meta.glob(
  "../../../station_maps/*.{jpg,jpeg,png,webp,JPG,JPEG,PNG,WEBP}",
  { eager: true, import: "default" }
);

const mapByCode = Object.fromEntries(Object.entries(stationMapModules).map(([path,url])=>[
  (path.split("/").pop()||"").split("_")[0].toUpperCase(),url
]));

const CODE_TO_STEMS = {
  ADI: ["ahmedabad", "ahemdabad", "adi"],
  SBC: ["bengaluru", "bangalore", "banglore", "sbc"],
  BHUJ: ["bhuj"],
  CDG: ["chandigarh", "cdg"],
  NZM: ["hazrat", "nizamuddin", "nzm"],
  PNBE: ["patna", "pnbe"],
};

const normalize = (value) =>
  String(value || "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .trim();

const imageByStem = Object.fromEntries(
  Object.entries(stationImageModules).map(([path, url]) => {
    const file = path.split("/").pop() || "";
    const stem = file.replace(/\.[^.]+$/, "").toLowerCase();
    return [stem, url];
  })
);

/**
 * Return the bundled image URL from `station img/` for a station if present.
 */
export function getStationImage(stationCode, stationName) {
  const code = String(stationCode || "").trim().toUpperCase();
  if (mapByCode[code]) return mapByCode[code];
  const candidates = CODE_TO_STEMS[code] || [];
  for (const stem of candidates) {
    if (imageByStem[stem]) return imageByStem[stem];
  }

  for (const [stem, url] of Object.entries(imageByStem)) {
    const normalizedStem = normalize(stem);
    if (candidates.some((c) => normalizedStem.includes(c))) {
      return url;
    }
  }

  const lowerCode = code.toLowerCase();
  if (lowerCode && imageByStem[lowerCode]) return imageByStem[lowerCode];

  const normalizedName = normalize(stationName);
  for (const [stem, url] of Object.entries(imageByStem)) {
    const normalizedStem = normalize(stem);
    if (!normalizedStem) continue;
    if (normalizedStem.length >= 4 && (` ${normalizedName} `).includes(` ${normalizedStem} `)) {
      return url;
    }
  }

  return null;
}
