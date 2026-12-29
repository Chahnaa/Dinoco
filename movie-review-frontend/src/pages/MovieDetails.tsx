import React, { useEffect, useMemo, useState } from "react";
import { useParams, Link } from "react-router-dom";
import { FaArrowLeft, FaBookmark, FaRegBookmark, FaStar } from "react-icons/fa";
import { getReviews, getMovieDetails } from "../api/api";
import ReviewSystem from "../components/ReviewSystem";
import AudienceMoodMeter from "../components/AudienceMoodMeter";
import MovieBadges from "../components/MovieBadges";
import ThrillPulse from "../components/ThrillPulse";
import { isWatchlisted, subscribeWatchlist, toggleWatchlistId } from "../utils/watchlist";

const ArrowLeftIcon = FaArrowLeft as unknown as React.ComponentType<{ className?: string }>;
const StarIcon = FaStar as unknown as React.ComponentType<{ className?: string }>;
const BookmarkIcon = FaBookmark as unknown as React.ComponentType<{ className?: string }>;
const BookmarkOutlineIcon = FaRegBookmark as unknown as React.ComponentType<{ className?: string }>;

interface Review {
  review_id: number;
  user_id: number;
  name?: string;
  rating: number;
  comment?: string;
  review_date?: string;
}

const MovieDetails: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const [reviews, setReviews] = useState<Review[]>([]);
  const [selectedMood, setSelectedMood] = useState<"mindBlowing" | "lovedIt" | "good" | "meh" | "boring" | null>(null);
  const [movie, setMovie] = useState<{ title?: string; genre?: string; language?: string; release_year?: number; avg_rating?: number; review_count?: number; duration_minutes?: number; poster_url?: string; description?: string } | null>(null);
  const [loading, setLoading] = useState(true);
  const [isSaved, setIsSaved] = useState(false);

  useEffect(() => {
    if (!id) return;
    setLoading(true);
    Promise.all([
      getReviews(Number(id)).catch(() => ({ data: [] })),
      getMovieDetails(Number(id)).catch(() => ({ data: { title: '' } }))
    ]).then(([reviewsRes, movieRes]) => {
      setReviews(reviewsRes.data);
      setMovie(movieRes.data);
      setLoading(false);
    });
  }, [id]);

  useEffect(() => {
    if (!id) return;
    const movieId = Number(id);
    setIsSaved(isWatchlisted(movieId));
    return subscribeWatchlist((ids) => setIsSaved(ids.includes(movieId)));
  }, [id]);

  const averageRating = useMemo(() => {
    if (reviews.length === 0) return 0;
    const total = reviews.reduce((sum, review) => sum + review.rating, 0);
    return Number((total / reviews.length).toFixed(1));
  }, [reviews]);

  const ratingBreakdown = useMemo(() => {
    const counts = [0, 0, 0, 0, 0];
    reviews.forEach(review => {
      if (review.rating >= 1 && review.rating <= 5) counts[review.rating - 1] += 1;
    });
    return counts.reverse();
  }, [reviews]);

  const moodCounts = useMemo(
    () => ({
      mindBlowing: reviews.filter(r => r.rating === 5).length,
      lovedIt: reviews.filter(r => r.rating === 4).length,
      good: reviews.filter(r => r.rating === 3).length,
      meh: reviews.filter(r => r.rating === 2).length,
      boring: reviews.filter(r => r.rating === 1).length,
    }),
    [reviews]
  );

  const handleMoodSelect = (mood: "mindBlowing" | "lovedIt" | "good" | "meh" | "boring") => {
    setSelectedMood(mood);
  };

  const avgRatingValue = useMemo(() => {
    if (movie?.avg_rating !== undefined && movie?.avg_rating !== null) {
      return Number(movie.avg_rating);
    }
    return averageRating;
  }, [movie?.avg_rating, averageRating]);

  const reviewCountValue = useMemo(() => {
    if (movie?.review_count !== undefined && movie?.review_count !== null) {
      return Number(movie.review_count);
    }
    return reviews.length;
  }, [movie?.review_count, reviews.length]);

  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-10">
      <Link to="/" className="inline-flex items-center gap-2 text-xs text-slate-400 hover:text-white">
        <ArrowLeftIcon /> Back to Home
      </Link>

      <section className="grid gap-8 lg:grid-cols-[0.45fr_0.55fr]">
        <div className="relative overflow-hidden rounded-3xl">
          <div className="absolute inset-0">
            <img
              src={movie?.poster_url?.startsWith("/")
                ? `${window.location.origin}${movie.poster_url}`
                : movie?.poster_url || "https://placehold.co/600x900/0f172a/ffffff?text=Poster"}
              alt=""
              className="h-full w-full object-cover blur-2xl scale-110 opacity-50"
            />
            <div className="absolute inset-0 bg-gradient-to-t from-black via-black/60 to-transparent" />
          </div>
          <div className="relative z-10 glass rounded-3xl p-4">
            <img
              src={movie?.poster_url?.startsWith("/")
                ? `${window.location.origin}${movie.poster_url}`
                : movie?.poster_url || "https://placehold.co/600x900/0f172a/ffffff?text=Poster"}
              alt={movie?.title || "Movie"}
              className="aspect-[2/3] w-full rounded-2xl object-cover"
            />
          </div>
        </div>
        <div className="space-y-6">
          <div className="space-y-3">
            <p className="text-xs uppercase tracking-[0.3em] text-red-400">Movie Spotlight</p>
            <h1 className="font-display text-3xl text-white lg:text-4xl">{movie?.title || "Loading..."}</h1>
            <MovieBadges avgRating={avgRatingValue} reviewCount={reviewCountValue} />
            <div className="flex flex-wrap items-center gap-4 text-sm text-slate-300">
              <div className="flex items-center gap-2">
                <StarIcon className="text-yellow-400" />
                <span>
                  {movie?.avg_rating !== undefined && movie?.avg_rating !== null
                    ? Number(movie.avg_rating).toFixed(1)
                    : averageRating || "New"}
                </span>
              </div>
              <span>{movie?.release_year || "2024"}</span>
              <span>{movie?.genre || "Action"} • {movie?.language || "Drama"}</span>
                <span>{movie?.duration_minutes ? `${movie.duration_minutes}m` : "Duration"}</span>
            </div>
            <p className="text-sm text-slate-300">
                {movie?.description || "An atmospheric journey through neon-lit streets where every choice reshapes the story. Drop your review and let the community decide the ending."}
            </p>
            <div className="flex flex-wrap gap-3">
              <button
                type="button"
                className="btn-primary"
                onClick={() => document.getElementById("reviews")?.scrollIntoView({ behavior: "smooth" })}
              >
                Add Review
              </button>
              <button
                type="button"
                className="btn-secondary"
                onClick={() => {
                  if (!id) return;
                  const next = toggleWatchlistId(Number(id));
                  setIsSaved(next.includes(Number(id)));
                }}
              >
                {isSaved ? (
                  <span className="flex items-center gap-2">
                    <BookmarkIcon className="text-red-400" /> Saved
                  </span>
                ) : (
                  <span className="flex items-center gap-2">
                    <BookmarkOutlineIcon /> Watchlist
                  </span>
                )}
              </button>
            </div>
          </div>

          <div className="glass rounded-2xl p-4">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-xs uppercase tracking-[0.2em] text-slate-400">Community Rating</p>
                <h3 className="text-2xl font-semibold text-white">{averageRating || "New"}</h3>
                <p className="text-xs text-slate-400">Based on {reviews.length} reviews</p>
              </div>
              <div className="text-xs text-slate-300">Top rated by night owls</div>
            </div>
            <div className="mt-4 space-y-2">
              {[5, 4, 3, 2, 1].map((star, index) => {
                const count = ratingBreakdown[index];
                const percentage = reviews.length ? (count / reviews.length) * 100 : 0;
                return (
                  <div key={star} className="flex items-center gap-3 text-xs text-slate-300">
                    <span>{star}★</span>
                    <div className="rating-bar flex-1">
                      <span style={{ width: `${percentage}%` }} />
                    </div>
                    <span>{count}</span>
                  </div>
                );
              })}
            </div>
          </div>

          <AudienceMoodMeter
            totalVotes={reviews.length}
            moodCounts={moodCounts}
            selectedMood={selectedMood || undefined}
            onSelectMood={handleMoodSelect}
          />

          <ThrillPulse
            reviews={reviews}
            averageRating={avgRatingValue}
            reviewCount={reviewCountValue}
          />
        </div>
      </section>

      <section id="reviews" className="space-y-6">
        <h2 className="text-2xl font-semibold text-white">Reviews & Ratings</h2>
        {!loading && id && (
          <ReviewSystem 
            movieId={Number(id)} 
            onReviewSubmitted={() => {
              getReviews(Number(id)).then(res => setReviews(res.data));
              getMovieDetails(Number(id)).then(res => setMovie(res.data));
            }}
          />
        )}
      </section>
    </div>
  );
};

export default MovieDetails;
