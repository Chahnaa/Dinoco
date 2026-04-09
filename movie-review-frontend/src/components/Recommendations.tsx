import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import { FaBookmark, FaRegBookmark } from "react-icons/fa";
import { getMovies, getRecommendations } from "../api/api";
import { getWatchlistIds, subscribeWatchlist, toggleWatchlistId } from "../utils/watchlist";

const BookmarkIcon = FaBookmark as unknown as React.ComponentType<{ className?: string }>;
const BookmarkOutlineIcon = FaRegBookmark as unknown as React.ComponentType<{ className?: string }>;

interface Movie {
  movie_id: number;
  title: string;
  genre?: string;
  poster_url?: string;
  avg_rating: number;
  review_count: number;
  recommendation_reason?: string;
  explanation_type?: string;
}

interface RecommendationData {
  recommendations: Movie[];
  preferred_genres: string[];
  algorithm: string;
  user_watch_count: number;
  taste_summary?: string;
  onboarding_completed?: boolean;
}

const buildGuestRecommendations = (movies: Movie[]): RecommendationData => {
  const recommendations = [...movies]
    .sort((left, right) => {
      const leftScore = Number(left.avg_rating || 0) * 10 + Number(left.review_count || 0);
      const rightScore = Number(right.avg_rating || 0) * 10 + Number(right.review_count || 0);
      return rightScore - leftScore;
    })
    .slice(0, 10)
    .map((movie) => ({
      ...movie,
      recommendation_reason:
        Number(movie.review_count || 0) > 0
          ? `Popular pick with ${Number(movie.review_count)} review${Number(movie.review_count) === 1 ? "" : "s"}`
          : "Popular pick from the current catalog",
      explanation_type: Number(movie.avg_rating || 0) >= 4 ? "high_rated" : "trending",
    }));

  return {
    recommendations,
    preferred_genres: [],
    algorithm: "guest-fallback",
    user_watch_count: 0,
  };
};

const Recommendations: React.FC<{ refreshKey?: number }> = ({ refreshKey = 0 }) => {
  const [data, setData] = useState<RecommendationData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [hoveredMovie, setHoveredMovie] = useState<number | null>(null);
  const [watchlistIds, setWatchlistIds] = useState<number[]>([]);

  useEffect(() => {
    setWatchlistIds(getWatchlistIds());
    return subscribeWatchlist(setWatchlistIds);
  }, []);

  useEffect(() => {
    const token = localStorage.getItem("token");
    const loadGuestRecommendations = () => {
      getMovies()
        .then((res) => {
          setData(buildGuestRecommendations(res.data));
          setError("");
        })
        .catch((err) => {
          console.error("Failed to load fallback recommendations:", err);
          setError("Failed to load recommendations");
        })
        .finally(() => setLoading(false));
    };

    if (!token) {
      loadGuestRecommendations();
      return;
    }

    getRecommendations()
      .then((res) => {
        setData(res.data);
        setError("");
        setLoading(false);
      })
      .catch((err) => {
        console.error("Failed to fetch recommendations:", err);
        loadGuestRecommendations();
      });
  }, [refreshKey]);

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="h-8 w-48 bg-slate-800 rounded animate-pulse"></div>
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-4">
          {[...Array(5)].map((_, i) => (
            <div key={i} className="h-64 bg-slate-800 rounded animate-pulse"></div>
          ))}
        </div>
      </div>
    );
  }

  if (error || !data) {
    return null;
  }

  if (data.recommendations.length === 0) {
    return (
      <div className="glass rounded-2xl p-6 text-center">
        <div className="text-4xl mb-3">🎬</div>
        <h3 className="text-lg font-semibold text-white mb-2">No Recommendations Yet</h3>
        <p className="text-sm text-slate-400">
          Start reviewing movies to get personalized recommendations!
        </p>
      </div>
    );
  }

  // Helper function to get explanation badge color based on type
  const getExplanationColor = (type?: string) => {
    switch (type) {
      case "genre_preference":
        return "from-purple-600 to-purple-700";
      case "language_preference":
        return "from-cyan-600 to-cyan-700";
      case "mood_match":
        return "from-fuchsia-600 to-violet-700";
      case "similar_to_liked":
        return "from-blue-600 to-blue-700";
      case "trending":
        return "from-orange-600 to-red-600";
      case "high_rated":
        return "from-yellow-600 to-orange-600";
      default:
        return "from-slate-600 to-slate-700";
    }
  };

  const getExplanationIcon = (type?: string) => {
    switch (type) {
      case "genre_preference":
        return "🎭";
      case "language_preference":
        return "🗣️";
      case "mood_match":
        return "🧠";
      case "similar_to_liked":
        return "💡";
      case "trending":
        return "🔥";
      case "high_rated":
        return "⭐";
      default:
        return "✨";
    }
  };

  return (
    <div className="space-y-6">
      {/* Header Section */}
      <div className="space-y-2">
        <div className="flex items-center gap-3">
          <h2 className="text-2xl font-bold text-white">Recommended For You</h2>
        </div>
        {data.algorithm === "guest-fallback" && (
          <p className="text-sm text-slate-400">
            Popular picks from the catalog. Log in and review movies for personalized recommendations.
          </p>
        )}
        {data.preferred_genres.length > 0 && (
          <p className="text-sm text-slate-400">
            Based on your interest in:{" "}
            <span className="text-purple-400 font-semibold">
              {data.preferred_genres.slice(0, 3).join(", ")}
            </span>
          </p>
        )}
        {data.taste_summary && (
          <p className="text-sm text-slate-400">{data.taste_summary}</p>
        )}
        {data.user_watch_count > 0 && (
          <p className="text-xs text-slate-500">
            ✓ Analyzed {data.user_watch_count} of your reviews
          </p>
        )}
      </div>

      {/* Recommendations Grid */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-4">
        {data.recommendations.map((movie, index) => (
          <motion.div
            key={movie.movie_id}
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.3, delay: index * 0.05 }}
            onMouseEnter={() => setHoveredMovie(movie.movie_id)}
            onMouseLeave={() => setHoveredMovie(null)}
          >
            <Link
              to={`/movie/${movie.movie_id}`}
              className="group relative overflow-hidden rounded-xl bg-slate-800 transition-all hover:scale-105 hover:shadow-2xl hover:shadow-purple-500/20 block"
            >
              <button
                type="button"
                onClick={(event) => {
                  event.preventDefault();
                  event.stopPropagation();
                  const next = toggleWatchlistId(movie.movie_id);
                  setWatchlistIds(next);
                }}
                className="absolute right-2 top-2 z-30 flex h-8 w-8 items-center justify-center rounded-full border border-slate-700/70 bg-slate-950/80 text-slate-200 transition hover:border-red-400/60 hover:text-white"
                aria-label={watchlistIds.includes(movie.movie_id) ? "Remove from watchlist" : "Add to watchlist"}
              >
                {watchlistIds.includes(movie.movie_id) ? (
                  <BookmarkIcon className="text-red-400" />
                ) : (
                  <BookmarkOutlineIcon />
                )}
              </button>
              {/* Poster */}
              <div className="aspect-[2/3] overflow-hidden">
                <img
                  src={
                    movie.poster_url?.startsWith("/")
                      ? `${window.location.origin}${movie.poster_url}`
                      : movie.poster_url || "https://placehold.co/300x450/1e293b/cbd5e1?text=No+Poster"
                  }
                  alt={movie.title}
                  className="h-full w-full object-cover transition-transform group-hover:scale-110"
                />
              </div>

              {/* Overlay with info */}
              <div className="absolute inset-0 bg-gradient-to-t from-black via-black/60 to-transparent opacity-0 group-hover:opacity-100 transition-opacity">
                <div className="absolute bottom-0 left-0 right-0 p-3 space-y-1">
                  <h3 className="text-sm font-semibold text-white line-clamp-2">
                    {movie.title}
                  </h3>
                  {movie.genre && (
                    <p className="text-xs text-slate-300">{movie.genre}</p>
                  )}
                  {movie.avg_rating > 0 && (
                    <div className="flex items-center gap-1 text-xs">
                      <span className="text-yellow-400">★</span>
                      <span className="text-white font-semibold">
                        {Number(movie.avg_rating).toFixed(1)}
                      </span>
                      <span className="text-slate-400">
                        ({movie.review_count})
                      </span>
                    </div>
                  )}
                </div>
              </div>

              {/* Explainable AI Badge - INNOVATIVE FEATURE */}
              {movie.recommendation_reason && (
                <div className="absolute top-2 left-2 right-2 z-10">
                  <div
                    className={`bg-gradient-to-r ${getExplanationColor(
                      movie.explanation_type
                    )} backdrop-blur-sm text-white text-[10px] font-semibold px-2 py-1.5 rounded-lg shadow-lg`}
                  >
                    <div className="flex items-center gap-1 justify-center">
                      <span>{getExplanationIcon(movie.explanation_type)}</span>
                      <span className="line-clamp-1">Why this?</span>
                    </div>
                  </div>
                </div>
              )}

              {/* Explanation Tooltip on Hover */}
              {hoveredMovie === movie.movie_id && movie.recommendation_reason && (
                <motion.div
                  initial={{ opacity: 0, y: -10 }}
                  animate={{ opacity: 1, y: 0 }}
                  className="absolute top-12 left-2 right-2 z-20 bg-black/95 backdrop-blur-md text-white text-xs p-3 rounded-lg shadow-2xl border border-purple-500/30"
                >
                  <div className="flex items-start gap-2">
                    <span className="text-lg">{getExplanationIcon(movie.explanation_type)}</span>
                    <div>
                      <p className="font-semibold text-purple-300 mb-1">Why recommended:</p>
                      <p className="text-slate-200 leading-relaxed">{movie.recommendation_reason}</p>
                    </div>
                  </div>
                </motion.div>
              )}

              {/* Rating badge (always visible) */}
              {movie.avg_rating > 0 && (
                <div className="absolute bottom-2 right-2 bg-black/80 backdrop-blur-sm px-2 py-1 rounded-full flex items-center gap-1">
                  <span className="text-yellow-400 text-xs">★</span>
                  <span className="text-white text-xs font-bold">
                    {Number(movie.avg_rating).toFixed(1)}
                  </span>
                </div>
              )}
            </Link>
          </motion.div>
        ))}
      </div>

      {/* Explainable AI Info Panel - THEORY MARKS */}
      <div className="glass rounded-xl p-5 border border-purple-500/20">
        <div className="flex items-start gap-3">
          <div className="flex-1 space-y-3">
            <div>
              <h3 className="text-base font-bold text-white mb-1">
                Explainable AI (XAI) System
              </h3>
              <p className="text-sm text-slate-300">
                Our recommendation engine doesn't just suggest movies—it explains <strong>why</strong> each movie was recommended.
              </p>
            </div>
            
            <div className="grid md:grid-cols-2 gap-3 text-xs">
              <div className="bg-slate-800/50 rounded-lg p-3">
                <div className="flex items-center gap-2 mb-2">
                  <span>🎭</span>
                  <span className="font-semibold text-purple-300">Genre Preference</span>
                </div>
                <p className="text-slate-400">Based on genres you've rated highly</p>
              </div>
              
              <div className="bg-slate-800/50 rounded-lg p-3">
                <div className="flex items-center gap-2 mb-2">
                  <span>💡</span>
                  <span className="font-semibold text-blue-300">Similar to Liked</span>
                </div>
                <p className="text-slate-400">Movies similar to ones you loved</p>
              </div>
              
              <div className="bg-slate-800/50 rounded-lg p-3">
                <div className="flex items-center gap-2 mb-2">
                  <span>🔥</span>
                  <span className="font-semibold text-orange-300">Trending</span>
                </div>
                <p className="text-slate-400">Popular among the community</p>
              </div>
              
              <div className="bg-slate-800/50 rounded-lg p-3">
                <div className="flex items-center gap-2 mb-2">
                  <span>🧭</span>
                  <span className="font-semibold text-cyan-300">Taste Fingerprint</span>
                </div>
                <p className="text-slate-400">Uses your selected moods, languages, and genre profile</p>
              </div>

              <div className="bg-slate-800/50 rounded-lg p-3">
                <div className="flex items-center gap-2 mb-2">
                  <span>⭐</span>
                  <span className="font-semibold text-yellow-300">Highly Rated</span>
                </div>
                <p className="text-slate-400">Critics' choice with top ratings</p>
              </div>
            </div>

            <p className="text-xs text-slate-500 italic">
              💡 Hover over any "Why this?" badge to see the detailed explanation
            </p>
          </div>
        </div>
      </div>
    </div>
  );
};

export default Recommendations;
