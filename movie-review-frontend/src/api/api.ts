import axios from "axios";

export const API_URL = process.env.REACT_APP_API_URL || "http://127.0.0.1:5002/api";

// Create axios instance with auth headers
const apiClient = axios.create({
  baseURL: API_URL,
});

// Add token to requests
apiClient.interceptors.request.use((config) => {
  const token = localStorage.getItem("token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Handle 401 errors
apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    // A 401 while signing in means "wrong details", so let the form show the message
    const url: string = error.config?.url || "";
    const isSigningIn = url.startsWith("/login") || url.startsWith("/password-reset");
    if (error.response?.status === 401 && !isSigningIn) {
      localStorage.removeItem("user");
      localStorage.removeItem("token");
      window.location.href = "/login";
    }
    return Promise.reject(error);
  }
);

export const getMovies = () => apiClient.get(`/movies`);
export const getMovieDetails = (id: number) => apiClient.get(`/movies/${id}`);
export const addMovie = (movie: any) => apiClient.post(`/movies`, movie);
export const editMovie = (id: number, movie: any) => apiClient.put(`/movies/${id}`, movie);
export const deleteMovie = (id: number) => apiClient.delete(`/movies/${id}`);

export const registerUser = (user: any) => apiClient.post(`/register`, user);
export const loginUser = (user: any) => apiClient.post(`/login`, user);
export const verifyLoginOtp = (payload: { email: string; code: string }) =>
  apiClient.post(`/login/verify-otp`, payload);
export const requestPasswordReset = (payload: { email: string }) =>
  apiClient.post(`/password-reset/request`, payload);
export const confirmPasswordReset = (payload: { email: string; code: string; new_password: string }) =>
  apiClient.post(`/password-reset/confirm`, payload);

export const getReviews = (movie_id: number) => apiClient.get(`/reviews/movie/${movie_id}`);
export const getMovieReviewStats = (movie_id: number) => apiClient.get(`/reviews/movie/${movie_id}/stats`);
export const getUserReviewForMovie = (movie_id: number, user_id: number) => apiClient.get(`/reviews/movie/${movie_id}/user/${user_id}`);
export const getUserReviews = () => apiClient.get(`/reviews/user`);
export const addReview = (review: any) => apiClient.post(`/reviews`, review);

export const deleteReview = (movie_id: number) => apiClient.delete(`/reviews/movie/${movie_id}`);

export const getStats = () => apiClient.get(`/stats`);
export const getAdminAnalytics = () => apiClient.get(`/admin/analytics`);
export const getRecommendations = () => apiClient.get(`/recommendations`);
export const getOnboardingPreferences = () => apiClient.get(`/onboarding/preferences`);
export const saveOnboardingPreferences = (payload: {
  favorite_genres: string[];
  favorite_languages: string[];
  favorite_moods: string[];
}) => apiClient.post(`/onboarding/preferences`, payload);
export const getTasteProfile = () => apiClient.get(`/user/taste-profile`);

export default axios;
