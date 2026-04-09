import React from "react";
import { motion, AnimatePresence } from "framer-motion";

interface OnboardingModalProps {
  open: boolean;
  submitting: boolean;
  initialGenres: string[];
  initialLanguages: string[];
  initialMoods: string[];
  onClose: () => void;
  onSubmit: (payload: {
    favorite_genres: string[];
    favorite_languages: string[];
    favorite_moods: string[];
  }) => void;
}

const GENRES = [
  "Action",
  "Adventure",
  "Animation",
  "Biography",
  "Comedy",
  "Crime",
  "Drama",
  "Family",
  "Fantasy",
  "Horror",
  "Mystery",
  "Romance",
  "Sci-Fi",
  "Sport",
  "Thriller",
];

const LANGUAGES = ["English"];
const MOODS = ["adventurous", "thought-provoking", "emotional", "feel-good", "intense", "inspiring"];

const toggleValue = (values: string[], value: string) =>
  values.includes(value) ? values.filter((item) => item !== value) : [...values, value];

const OnboardingModal: React.FC<OnboardingModalProps> = ({
  open,
  submitting,
  initialGenres,
  initialLanguages,
  initialMoods,
  onClose,
  onSubmit,
}) => {
  const [genres, setGenres] = React.useState<string[]>(initialGenres);
  const [languages, setLanguages] = React.useState<string[]>(initialLanguages);
  const [moods, setMoods] = React.useState<string[]>(initialMoods);

  React.useEffect(() => {
    setGenres(initialGenres);
    setLanguages(initialLanguages);
    setMoods(initialMoods);
  }, [initialGenres, initialLanguages, initialMoods, open]);

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          className="fixed inset-0 z-[1200] overflow-y-auto bg-black/70 px-4 pb-4 pt-24 backdrop-blur-sm"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
        >
          <motion.div
            initial={{ opacity: 0, y: 16, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 12, scale: 0.98 }}
            className="mx-auto flex w-full max-w-3xl flex-col rounded-3xl border border-slate-800/70 bg-slate-950/95 shadow-[0_40px_120px_rgba(0,0,0,0.55)]"
          >
            <div className="max-h-[calc(100vh-7rem)] overflow-y-auto px-5 py-5 sm:px-6 sm:py-6">
              <div className="space-y-2">
                <p className="text-[11px] uppercase tracking-[0.35em] text-red-300">Taste Setup</p>
                <h2 className="font-display text-3xl leading-tight text-white">Teach Dinoco your taste</h2>
                <p className="max-w-2xl text-sm text-slate-400">
                  Pick a few genres, languages, and moods. This shapes your taste fingerprint and improves recommendations immediately.
                </p>
              </div>

              <div className="mt-6 space-y-5">
                <section className="space-y-3">
                  <h3 className="text-sm font-semibold uppercase tracking-[0.2em] text-slate-200">Favorite Genres</h3>
                  <div className="flex flex-wrap gap-2">
                    {GENRES.map((genre) => (
                      <button
                        key={genre}
                        type="button"
                        onClick={() => setGenres((current) => toggleValue(current, genre).slice(0, 5))}
                        className={`rounded-full border px-4 py-2 text-xs font-semibold uppercase tracking-wide transition ${
                          genres.includes(genre)
                            ? "border-red-400/60 bg-red-500/15 text-white"
                            : "border-slate-700/70 bg-slate-900/70 text-slate-300"
                        }`}
                      >
                        {genre}
                      </button>
                    ))}
                  </div>
                </section>

                <section className="space-y-3">
                  <h3 className="text-sm font-semibold uppercase tracking-[0.2em] text-slate-200">Preferred Languages</h3>
                  <div className="flex flex-wrap gap-2">
                    {LANGUAGES.map((language) => (
                      <button
                        key={language}
                        type="button"
                        onClick={() => setLanguages((current) => toggleValue(current, language).slice(0, 5))}
                        className={`rounded-full border px-4 py-2 text-xs font-semibold uppercase tracking-wide transition ${
                          languages.includes(language)
                            ? "border-cyan-400/60 bg-cyan-500/15 text-white"
                            : "border-slate-700/70 bg-slate-900/70 text-slate-300"
                        }`}
                      >
                        {language}
                      </button>
                    ))}
                  </div>
                </section>

                <section className="space-y-3">
                  <h3 className="text-sm font-semibold uppercase tracking-[0.2em] text-slate-200">Movie Moods</h3>
                  <div className="flex flex-wrap gap-2">
                    {MOODS.map((mood) => (
                      <button
                        key={mood}
                        type="button"
                        onClick={() => setMoods((current) => toggleValue(current, mood).slice(0, 5))}
                        className={`rounded-full border px-4 py-2 text-xs font-semibold uppercase tracking-wide transition ${
                          moods.includes(mood)
                            ? "border-purple-400/60 bg-purple-500/15 text-white"
                            : "border-slate-700/70 bg-slate-900/70 text-slate-300"
                        }`}
                      >
                        {mood}
                      </button>
                    ))}
                  </div>
                </section>
              </div>

              <div className="mt-8 flex flex-wrap justify-end gap-3 border-t border-slate-800/70 pt-5">
                <button
                  type="button"
                  onClick={onClose}
                  className="rounded-xl border border-slate-700/70 px-4 py-3 text-xs font-semibold uppercase tracking-wide text-slate-300"
                >
                  Maybe Later
                </button>
                <button
                  type="button"
                  disabled={submitting}
                  onClick={() =>
                    onSubmit({
                      favorite_genres: genres,
                      favorite_languages: languages,
                      favorite_moods: moods,
                    })
                  }
                  className="rounded-xl bg-red-500 px-4 py-3 text-xs font-semibold uppercase tracking-wide text-white disabled:opacity-60"
                >
                  {submitting ? "Saving..." : "Save My Taste"}
                </button>
              </div>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
};

export default OnboardingModal;
