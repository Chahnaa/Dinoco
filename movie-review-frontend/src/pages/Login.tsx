import React, { useState } from 'react'
import {
  confirmPasswordReset,
  loginUser,
  registerUser,
  requestPasswordReset,
  verifyLoginOtp,
} from '../api/api'
import { useNavigate } from 'react-router-dom'
import { motion } from 'framer-motion'

type AuthMode = 'signin' | 'signup' | 'otp' | 'forgot' | 'reset'

const EMAIL_PATTERN = /^[A-Za-z0-9._%+-]+@(?!(?:\d+\.)+\d+$)(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}$/

const isValidEmail = (value: string) => EMAIL_PATTERN.test(value.trim())

const Login: React.FC = () => {
  const [mode, setMode] = useState<AuthMode>('signin')
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [otpCode, setOtpCode] = useState('')
  const [otpEmail, setOtpEmail] = useState('')
  const [devOtp, setDevOtp] = useState('')
  const [resetCode, setResetCode] = useState('')
  const [resetPassword, setResetPassword] = useState('')
  const [resetConfirmPassword, setResetConfirmPassword] = useState('')
  const [resetEmail, setResetEmail] = useState('')
  const [devResetCode, setDevResetCode] = useState('')
  const navigate = useNavigate()

  const resetAuthFields = () => {
    setPassword('')
    setConfirmPassword('')
    setOtpCode('')
    setDevOtp('')
    setResetCode('')
    setResetPassword('')
    setResetConfirmPassword('')
    setDevResetCode('')
  }

  const switchMode = (nextMode: AuthMode) => {
    resetAuthFields()
    setMode(nextMode)
  }

  const handleSignIn = (e: React.FormEvent) => {
    e.preventDefault()
    if (!isValidEmail(email)) {
      alert('Enter a valid email address')
      return
    }
    loginUser({ email, password })
      .then(res => {
        if (res.data?.otp_required) {
          setOtpEmail(res.data.email || email)
          setDevOtp(res.data.dev_otp || '')
          setMode('otp')
          return
        }
        localStorage.setItem('user', JSON.stringify(res.data.user))
        navigate('/account')
      })
      .catch((error) => {
        const errorMsg = error.response?.data?.message || 'Sign in failed'
        alert(errorMsg)
      })
  }

  const handleVerifyOtp = (e: React.FormEvent) => {
    e.preventDefault()
    if (!otpCode.trim()) return
    if (!isValidEmail(otpEmail)) {
      alert('Enter a valid email address')
      return
    }
    verifyLoginOtp({ email: otpEmail, code: otpCode })
      .then(res => {
        localStorage.setItem('user', JSON.stringify(res.data.user))
        localStorage.setItem('token', res.data.token)
        navigate(res.data.user?.role === 'admin' ? '/account' : '/')
      })
      .catch((error) => {
        const errorMsg = error.response?.data?.message || 'OTP verification failed'
        alert(errorMsg)
      })
  }

  const handleSignUp = (e: React.FormEvent) => {
    e.preventDefault()
    if (!name.trim()) {
      alert('Name is required')
      return
    }
    if (!isValidEmail(email)) {
      alert('Enter a valid email address')
      return
    }
    if (password !== confirmPassword) {
      alert('Passwords do not match')
      return
    }
    registerUser({ name, email, password })
      .then(() => {
        alert('Account created successfully! Please sign in.')
        setName('')
        setPassword('')
        setConfirmPassword('')
        switchMode('signin')
      })
      .catch((error) => {
        const errorMsg = error.response?.data?.message || 'Sign up failed'
        alert(errorMsg)
      })
  }

  const handleRequestReset = (e: React.FormEvent) => {
    e.preventDefault()
    if (!isValidEmail(email)) {
      alert('Enter a valid email address')
      return
    }
    requestPasswordReset({ email })
      .then((res) => {
        setResetEmail(email)
        setDevResetCode(res.data?.dev_reset_code || '')
        setMode('reset')
        alert(res.data?.message || 'If that email exists, a reset code has been sent.')
      })
      .catch((error) => {
        const errorMsg = error.response?.data?.message || 'Failed to send reset code'
        alert(errorMsg)
      })
  }

  const handleConfirmReset = (e: React.FormEvent) => {
    e.preventDefault()
    if (!isValidEmail(resetEmail)) {
      alert('Enter a valid email address')
      return
    }
    if (resetPassword !== resetConfirmPassword) {
      alert('Passwords do not match')
      return
    }
    confirmPasswordReset({
      email: resetEmail,
      code: resetCode,
      new_password: resetPassword,
    })
      .then((res) => {
        alert(res.data?.message || 'Password updated successfully.')
        setEmail(resetEmail)
        setResetEmail('')
        switchMode('signin')
      })
      .catch((error) => {
        const errorMsg = error.response?.data?.message || 'Failed to reset password'
        alert(errorMsg)
      })
  }

  const title =
    mode === 'otp'
      ? 'Verify Email'
      : mode === 'signup'
        ? 'Create Account'
        : mode === 'forgot'
          ? 'Reset Password'
          : mode === 'reset'
            ? 'Choose New Password'
            : 'Sign In'

  const subtitle =
    mode === 'otp'
      ? 'Enter the 6-digit code sent to your email'
      : mode === 'signup'
        ? 'Join the critics circle'
        : mode === 'forgot'
          ? 'We will send a reset code to your email'
          : mode === 'reset'
            ? 'Enter the reset code and choose a new password'
            : 'Access your account'

  return (
    <div className="mx-auto flex max-w-4xl items-center justify-center">
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5 }}
        className="glass w-full max-w-md rounded-3xl p-6"
      >
        <div className="mb-6 text-center">
          <p className="text-xs uppercase tracking-[0.3em] text-red-400">Dinoco</p>
          <h2 className="mt-2 font-display text-3xl text-white">{title}</h2>
          <p className="text-xs text-slate-400">{subtitle}</p>
        </div>

        {mode === 'otp' ? (
          <form className="space-y-4" onSubmit={handleVerifyOtp}>
            <div className="space-y-2">
              <label className="text-xs font-semibold text-slate-300">Verification Code</label>
              <input
                type="text"
                inputMode="numeric"
                maxLength={6}
                className="w-full rounded-xl border border-slate-700/60 bg-slate-950/60 px-4 py-3 text-sm text-white outline-none tracking-[0.4em] text-center"
                placeholder="••••••"
                value={otpCode}
                onChange={e => setOtpCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
                required
              />
            </div>
            {devOtp && (
              <div className="rounded-xl border border-slate-800/60 bg-slate-950/60 px-3 py-2 text-[10px] text-slate-300">
                Dev OTP: <span className="text-white">{devOtp}</span>
              </div>
            )}
            <button className="w-full rounded-xl bg-red-500 px-4 py-3 text-xs font-semibold uppercase tracking-wide text-white">
              Verify & Sign In
            </button>
            <button
              type="button"
              className="w-full rounded-xl border border-slate-700/60 px-4 py-3 text-xs font-semibold uppercase tracking-wide text-slate-300"
              onClick={() => switchMode('signin')}
            >
              Back to Sign In
            </button>
          </form>
        ) : mode === 'forgot' ? (
          <form className="space-y-4" onSubmit={handleRequestReset}>
            <div className="space-y-2">
              <label className="text-xs font-semibold text-slate-300">Email Address</label>
              <input
                type="email"
                className="w-full rounded-xl border border-slate-700/60 bg-slate-950/60 px-4 py-3 text-sm text-white outline-none"
                placeholder="Enter your email"
                value={email}
                onChange={e => setEmail(e.target.value)}
                required
              />
            </div>
            <button className="w-full rounded-xl bg-red-500 px-4 py-3 text-xs font-semibold uppercase tracking-wide text-white">
              Send Reset Code
            </button>
            <button
              type="button"
              className="w-full rounded-xl border border-slate-700/60 px-4 py-3 text-xs font-semibold uppercase tracking-wide text-slate-300"
              onClick={() => switchMode('signin')}
            >
              Back to Sign In
            </button>
          </form>
        ) : mode === 'reset' ? (
          <form className="space-y-4" onSubmit={handleConfirmReset}>
            <div className="space-y-2">
              <label className="text-xs font-semibold text-slate-300">Email Address</label>
              <input
                type="email"
                className="w-full rounded-xl border border-slate-700/60 bg-slate-950/60 px-4 py-3 text-sm text-slate-400 outline-none"
                value={resetEmail}
                readOnly
              />
            </div>
            <div className="space-y-2">
              <label className="text-xs font-semibold text-slate-300">Reset Code</label>
              <input
                type="text"
                inputMode="numeric"
                maxLength={6}
                className="w-full rounded-xl border border-slate-700/60 bg-slate-950/60 px-4 py-3 text-sm text-white outline-none tracking-[0.35em] text-center"
                placeholder="••••••"
                value={resetCode}
                onChange={e => setResetCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
                required
              />
            </div>
            {devResetCode && (
              <div className="rounded-xl border border-slate-800/60 bg-slate-950/60 px-3 py-2 text-[10px] text-slate-300">
                Dev reset code: <span className="text-white">{devResetCode}</span>
              </div>
            )}
            <div className="space-y-2">
              <label className="text-xs font-semibold text-slate-300">New Password</label>
              <input
                type="password"
                className="w-full rounded-xl border border-slate-700/60 bg-slate-950/60 px-4 py-3 text-sm text-white outline-none"
                placeholder="Enter new password"
                value={resetPassword}
                onChange={e => setResetPassword(e.target.value)}
                required
              />
            </div>
            <div className="space-y-2">
              <label className="text-xs font-semibold text-slate-300">Confirm New Password</label>
              <input
                type="password"
                className="w-full rounded-xl border border-slate-700/60 bg-slate-950/60 px-4 py-3 text-sm text-white outline-none"
                placeholder="Confirm new password"
                value={resetConfirmPassword}
                onChange={e => setResetConfirmPassword(e.target.value)}
                required
              />
            </div>
            <button className="w-full rounded-xl bg-red-500 px-4 py-3 text-xs font-semibold uppercase tracking-wide text-white">
              Update Password
            </button>
            <button
              type="button"
              className="w-full rounded-xl border border-slate-700/60 px-4 py-3 text-xs font-semibold uppercase tracking-wide text-slate-300"
              onClick={() => {
                setResetEmail('')
                switchMode('signin')
              }}
            >
              Back to Sign In
            </button>
          </form>
        ) : (
          <form className="space-y-4" onSubmit={mode === 'signup' ? handleSignUp : handleSignIn}>
            {mode === 'signup' && (
              <div className="space-y-2">
                <label className="text-xs font-semibold text-slate-300">Full Name</label>
                <input
                  type="text"
                  className="w-full rounded-xl border border-slate-700/60 bg-slate-950/60 px-4 py-3 text-sm text-white outline-none"
                  placeholder="Enter your full name"
                  value={name}
                  onChange={e => setName(e.target.value)}
                  required
                />
              </div>
            )}
            <div className="space-y-2">
              <label className="text-xs font-semibold text-slate-300">Email Address</label>
              <input
                type="email"
                className="w-full rounded-xl border border-slate-700/60 bg-slate-950/60 px-4 py-3 text-sm text-white outline-none"
                placeholder="Enter your email"
                value={email}
                onChange={e => setEmail(e.target.value)}
                required
              />
            </div>
            <div className="space-y-2">
              <label className="text-xs font-semibold text-slate-300">Password</label>
              <input
                type="password"
                className="w-full rounded-xl border border-slate-700/60 bg-slate-950/60 px-4 py-3 text-sm text-white outline-none"
                placeholder={mode === 'signup' ? 'Create a password' : 'Enter your password'}
                value={password}
                onChange={e => setPassword(e.target.value)}
                required
              />
            </div>
            {mode === 'signup' && (
              <div className="space-y-2">
                <label className="text-xs font-semibold text-slate-300">Confirm Password</label>
                <input
                  type="password"
                  className="w-full rounded-xl border border-slate-700/60 bg-slate-950/60 px-4 py-3 text-sm text-white outline-none"
                  placeholder="Confirm your password"
                  value={confirmPassword}
                  onChange={e => setConfirmPassword(e.target.value)}
                  required
                />
              </div>
            )}
            <button className="w-full rounded-xl bg-red-500 px-4 py-3 text-xs font-semibold uppercase tracking-wide text-white">
              {mode === 'signup' ? 'Sign Up' : 'Sign In'}
            </button>
          </form>
        )}

        {mode !== 'otp' && mode !== 'forgot' && mode !== 'reset' && (
          <div className="mt-4 text-center text-xs text-slate-400">
            {mode === 'signup' ? 'Already have an account?' : "Don't have an account?"}{' '}
            <button
              type="button"
              className="text-red-300 hover:text-white"
              onClick={() => {
                setName('')
                setEmail('')
                setPassword('')
                setConfirmPassword('')
                switchMode(mode === 'signup' ? 'signin' : 'signup')
              }}
            >
              {mode === 'signup' ? 'Sign In' : 'Sign Up'}
            </button>
            {mode === 'signin' && (
              <>
                <span className="mx-2 text-slate-600">•</span>
                <button
                  type="button"
                  className="text-[9px] font-medium uppercase tracking-[0.12em] text-red-300 hover:text-white"
                  onClick={() => switchMode('forgot')}
                >
                  Forgot Password?
                </button>
              </>
            )}
          </div>
        )}
      </motion.div>
    </div>
  )
}

export default Login
