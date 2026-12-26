import { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowRight, BarChart3, CheckCircle2, GraduationCap, RefreshCw, ShieldCheck, Sparkles } from 'lucide-react';
import { api } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { Alert } from '../components/UI';

const PROFILES = [
  { key: 'student', label: 'Student', desc: 'Take exams and view study plan' },
  { key: 'instructor', label: 'Instructor', desc: 'Manage courses, AI quiz and reports' },
  { key: 'admin', label: 'Admin', desc: 'Manage users and enrollments' },
];

export default function LoginPage() {
  const { login, register } = useAuth();
  const navigate = useNavigate();
  const [mode, setMode] = useState('login');
  const [profile, setProfile] = useState('student');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [departments, setDepartments] = useState([]);
  const [department, setDepartment] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [captcha, setCaptcha] = useState(null);
  const [captchaAnswer, setCaptchaAnswer] = useState('');
  const [captchaLoading, setCaptchaLoading] = useState(false);

  const loadCaptcha = useCallback(async () => {
    setCaptchaLoading(true);
    try {
      const data = await api.get('/auth/captcha');
      setCaptcha(data);
      setCaptchaAnswer('');
    } catch {
      setError('Could not load the security check. Please refresh the page.');
    } finally {
      setCaptchaLoading(false);
    }
  }, []);

  const loadDepartments = useCallback(async () => {
    try {
      const data = await api.get('/auth/departments');
      setDepartments(data);
      setDepartment((current) =>
        data.some((d) => d.name === current) ? current : data[0]?.name || ''
      );
    } catch {
      setError('Could not load the department list. Please refresh the page.');
    }
  }, []);

  useEffect(() => {
    loadCaptcha();
    loadDepartments();
  }, [loadCaptcha, loadDepartments]);

  const selectedDepartment = departments.find((d) => d.name === department);
  const rollNumber = selectedDepartment?.next_roll_number || '';

  async function handleSubmit(e) {
    e.preventDefault();
    setError('');
    if (captcha?.enabled && !captchaAnswer.trim()) {
      setError('Please solve the CAPTCHA security check.');
      return;
    }
    setSubmitting(true);
    try {
      const captchaPayload = {
        captcha_token: captcha?.captcha_token,
        captcha_answer: captchaAnswer.trim(),
      };
      let loggedUser;
      if (mode === 'login') {
        loggedUser = await login(email, password, captchaPayload, profile);
      } else {
        loggedUser = await register({
          full_name: fullName,
          email,
          password,
          department,
          ...captchaPayload,
        });
      }
      const target =
        loggedUser.role === 'admin'
          ? '/admin'
          : loggedUser.role === 'instructor'
          ? '/instructor'
          : '/student';
      navigate(target, { replace: true });
    } catch (err) {
      setError(err.message || 'Authentication failed');
      loadCaptcha();
      if (mode === 'register') loadDepartments();
    } finally {
      setSubmitting(false);
    }
  }

  function selectProfile(acc) {
    setMode('login');
    setProfile(acc.key);
    setEmail('');
    setPassword('');
    setError('');
  }

  function switchMode(nextMode) {
    setMode(nextMode);
    setEmail('');
    setPassword('');
    setError('');
  }

  return (
    <div className="min-h-screen grid lg:grid-cols-12 bg-[#F6F7F9]">
      {/* Left Brand Panel */}
      <div className="hidden lg:flex lg:col-span-6 flex-col justify-between bg-navy-900 px-12 py-10 text-white relative overflow-hidden">
        <div className="pointer-events-none absolute -right-24 -top-24 h-80 w-80 rounded-full bg-blue-600/20 blur-3xl" />
        <div className="pointer-events-none absolute -bottom-24 left-12 h-72 w-72 rounded-full bg-emerald-500/10 blur-3xl" />

        <div className="relative z-10 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-600 shadow-lg">
            <GraduationCap className="h-5 w-5" />
          </div>
          <div>
            <p className="font-display text-xl font-bold leading-none">ScholarPulse</p>
            <p className="mt-1 text-xs text-slate-400">Student Learning & Performance Analytics</p>
          </div>
        </div>

        <div className="relative z-10 max-w-lg">
          <div className="inline-flex items-center gap-1.5 rounded-full border border-blue-400/25 bg-blue-500/10 px-3 py-1 text-xs font-medium text-blue-200 mb-6">
            <Sparkles className="h-3.5 w-3.5" />
            AI-Assisted Academic Platform
          </div>
          <h1 className="font-display text-4xl font-extrabold leading-tight tracking-tight">
            Clear learning outcomes for every assessment.
          </h1>
          <p className="mt-4 text-sm leading-relaxed text-slate-300">
            Courses, AI quizzes, timed exams, and study plans in one place.
          </p>

          <div className="mt-8 space-y-3.5">
            {[
              { icon: ShieldCheck, text: 'Safe access for every role' },
              { icon: CheckCircle2, text: 'Timed exams that survive page refresh' },
              { icon: BarChart3, text: 'Topic analytics and study plans' },
            ].map((item) => (
              <div key={item.text} className="flex items-start gap-3 text-sm text-slate-200">
                <item.icon className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
                <span>{item.text}</span>
              </div>
            ))}
          </div>
        </div>

      </div>

      {/* Right Auth Form */}
      <div className="flex flex-col justify-center px-6 py-10 sm:px-10 lg:col-span-6 lg:px-16">
        <div className="mx-auto w-full max-w-md">
          <div className="mb-6 flex items-center gap-2.5 lg:hidden">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-navy-800 text-white">
              <GraduationCap className="h-5 w-5" />
            </div>
            <span className="font-display text-lg font-bold text-slate-900">ScholarPulse</span>
          </div>

          <div className="card p-6 sm:p-8 shadow-soft">
            <div className="mb-6 flex rounded-lg bg-slate-100 p-1">
              <button
                type="button"
                onClick={() => switchMode('login')}
                className={`flex-1 rounded-md py-1.5 text-sm font-medium transition-all ${
                  mode === 'login' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                Sign in
              </button>
              <button
                type="button"
                onClick={() => switchMode('register')}
                className={`flex-1 rounded-md py-1.5 text-sm font-medium transition-all ${
                  mode === 'register' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                Student Sign up
              </button>
            </div>

            <h2 className="text-xl font-bold text-slate-900">
              {mode === 'login' ? 'Welcome back' : 'Create your student account'}
            </h2>
            <p className="mt-1 text-xs text-slate-500">
              {mode === 'login'
                ? 'Select your profile and sign in. The account role must match the selected profile.'
                : 'Sign up as a student. Ask Admin for instructor access.'}
            </p>

            {mode === 'login' && (
              <div className="mt-5">
                <p className="label-text">Select Profile</p>
                <div className="grid grid-cols-3 gap-2">
                  {PROFILES.map((acc) => (
                    <button
                      key={acc.key}
                      type="button"
                      onClick={() => selectProfile(acc)}
                      className={`rounded-lg border px-2 py-2 text-center text-xs font-semibold transition-all ${
                        profile === acc.key
                          ? 'border-blue-500 bg-blue-50 text-blue-700'
                          : 'border-slate-200 bg-white text-slate-600 hover:border-slate-300 hover:bg-slate-50'
                      }`}
                    >
                      {acc.label}
                    </button>
                  ))}
                </div>
                <p className="mt-1.5 text-[11px] text-slate-500">
                  {PROFILES.find((p) => p.key === profile)?.desc}
                </p>
              </div>
            )}

            {error && (
              <div className="mt-4">
                <Alert variant="danger">{error}</Alert>
              </div>
            )}

            <form onSubmit={handleSubmit} className="mt-5 space-y-4">
              {mode === 'register' && (
                <>
                  <div>
                    <label className="label-text">Full Name</label>
                    <input
                      className="input-field"
                      required
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      placeholder="e.g. Riya Kulkarni"
                    />
                  </div>
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <label className="label-text" htmlFor="signup-department">
                        Department
                      </label>
                      <select
                        id="signup-department"
                        className="input-field"
                        required
                        value={department}
                        onChange={(e) => setDepartment(e.target.value)}
                      >
                        {departments.length === 0 && (
                          <option value="">Loading...</option>
                        )}
                        {departments.map((d) => (
                          <option key={d.name} value={d.name}>
                            {d.name}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="label-text">Roll Number</label>
                      <input
                        className="input-field bg-slate-50 text-slate-600"
                        value={rollNumber}
                        readOnly
                        tabIndex={-1}
                        title="Roll number is set from the department"
                        placeholder="Select a department"
                      />
                    </div>
                  </div>
                  <p className="text-[11px] text-slate-500">
                    The roll number is set from the department: Computer Science
                    starts with cs, Information Technology with it, and Data
                    Science with ds.
                  </p>
                </>
              )}

              <div>
                <label className="label-text">Email Address</label>
                <input
                  type="email"
                  className="input-field"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder={mode === 'register' ? 'you@gmail.com' : 'Enter your email'}
                />
                {mode === 'register' && (
                  <p className="mt-1 text-[11px] text-slate-500">
                    Students can use any personal email. Instructor and Admin
                    accounts use @scholarpulse.edu.
                  </p>
                )}
              </div>

              <div>
                <label className="label-text">Password</label>
                <input
                  type="password"
                  className="input-field"
                  required
                  minLength={8}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                />
                {mode === 'register' && (
                  <p className="mt-1 text-[11px] text-slate-500">
                    8+ characters with upper, lower, number, and symbol.
                  </p>
                )}
              </div>

              {captcha?.enabled !== false && (
                <div>
                  <label className="label-text">Security Check (CAPTCHA)</label>
                  {captchaLoading && !captcha ? (
                    <div className="flex h-12 items-center justify-center rounded-lg border border-slate-200 bg-slate-50 text-xs text-slate-500">
                      Loading security check...
                    </div>
                  ) : captcha ? (
                    <div className="flex items-center gap-3">
                      <img
                        src={captcha.image_data_url}
                        alt="CAPTCHA math challenge"
                        className="h-12 w-44 rounded-lg border border-slate-200 bg-white object-contain"
                      />
                      <button
                        type="button"
                        onClick={loadCaptcha}
                        disabled={captchaLoading}
                        className="btn-secondary px-2.5 py-2"
                        title="Get a new CAPTCHA"
                        aria-label="Refresh CAPTCHA"
                      >
                        <RefreshCw className={`h-4 w-4 ${captchaLoading ? 'animate-spin' : ''}`} />
                      </button>
                    </div>
                  ) : null}
                  <input
                    className="input-field mt-2"
                    required={captcha?.enabled !== false}
                    value={captchaAnswer}
                    onChange={(e) => setCaptchaAnswer(e.target.value)}
                    placeholder="Enter the answer"
                    autoComplete="off"
                    inputMode="numeric"
                    aria-label="CAPTCHA answer"
                  />
                  <p className="mt-1 text-[11px] text-slate-500">
                    Solve the math question. Each CAPTCHA works once.
                  </p>
                </div>
              )}

              <button type="submit" disabled={submitting} className="btn-primary w-full py-2.5">
                {submitting ? 'Please wait...' : mode === 'login' ? 'Sign in to workspace' : 'Create account'}
                <ArrowRight className="h-4 w-4" />
              </button>
            </form>
          </div>
        </div>
      </div>
    </div>
  );
}
