import React from "react";
import { motion } from "framer-motion";

interface TasteProfile {
  summary: string;
  preferences: {
    favorite_genres: string[];
    favorite_languages: string[];
    favorite_moods: string[];
    onboarding_completed: boolean;
  };
  insights: {
    top_genres: string[];
    top_languages: string[];
    dominant_moods: string[];
    review_count: number;
  };
}

const ChipRow: React.FC<{ label: string; items: string[]; accent: string }> = ({ label, items, accent }) => {
  if (items.length === 0) return null;

  return (
    <div className="space-y-2">
      <p className="text-[10px] uppercase tracking-[0.28em] text-slate-400">{label}</p>
      <div className="flex flex-wrap gap-2">
        {items.map((item) => (
          <span
            key={`${label}-${item}`}
            className={`rounded-full border px-3 py-1 text-[11px] font-semibold uppercase tracking-wide ${accent}`}
          >
            {item}
          </span>
        ))}
      </div>
    </div>
  );
};

const TasteProfileCard: React.FC<{
  profile: TasteProfile;
  onEdit: () => void;
}> = ({ profile, onEdit }) => {
  return (
    <motion.section
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4 }}
      className="glass flex w-full flex-col gap-5 rounded-3xl border border-slate-800/60 p-5"
    >
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-2">
          <p className="text-[11px] uppercase tracking-[0.35em] text-cyan-300">Taste Fingerprint</p>
          <h2 className="font-display text-2xl text-white">Your cinematic identity</h2>
          <p className="max-w-2xl text-sm text-slate-300">{profile.summary}</p>
        </div>
        <button
          type="button"
          onClick={onEdit}
          className="rounded-xl border border-slate-700/70 px-4 py-2 text-xs font-semibold uppercase tracking-wide text-slate-200"
        >
          Refine Taste
        </button>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <ChipRow
          label="Favorite Genres"
          items={profile.preferences.favorite_genres.length > 0 ? profile.preferences.favorite_genres : profile.insights.top_genres}
          accent="border-red-400/40 bg-red-500/10 text-red-100"
        />
        <ChipRow
          label="Preferred Languages"
          items={profile.preferences.favorite_languages.length > 0 ? profile.preferences.favorite_languages : profile.insights.top_languages}
          accent="border-cyan-400/40 bg-cyan-500/10 text-cyan-100"
        />
        <ChipRow
          label="Mood Signature"
          items={profile.preferences.favorite_moods.length > 0 ? profile.preferences.favorite_moods : profile.insights.dominant_moods}
          accent="border-purple-400/40 bg-purple-500/10 text-purple-100"
        />
        <div className="rounded-2xl border border-slate-800/70 bg-slate-950/50 p-4">
          <p className="text-[10px] uppercase tracking-[0.28em] text-slate-400">Profile Signal</p>
          <p className="mt-3 text-3xl font-semibold text-white">{profile.insights.review_count}</p>
          <p className="mt-1 text-sm text-slate-400">reviews analyzed to shape your recommendations</p>
        </div>
      </div>
    </motion.section>
  );
};

export default TasteProfileCard;
