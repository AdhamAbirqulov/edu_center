import { useCallback, useEffect, useState } from 'react'

const API = (import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000/api/v1').replace(/\/$/, '')
const NAV = [
  { key: 'overview', label: 'Overview', icon: '⌂' },
  { key: 'groups', label: 'My groups', icon: '▦' },
  { key: 'students', label: 'Students', icon: '♙', admin: true },
  { key: 'teachers', label: 'Teachers', icon: '♧', admin: true },
  { key: 'subjects', label: 'Subjects', icon: '▤' },
  { key: 'attendance', label: 'Attendance', icon: '✓' },
]

async function request(path, options = {}) {
  const { unauthenticated = false, ...fetchOptions } = options
  const token = unauthenticated ? null : localStorage.getItem('access')
  const headers = { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}), ...options.headers }
  let response = await fetch(`${API}${path}`, { ...fetchOptions, headers })
  if (!unauthenticated && response.status === 401 && localStorage.getItem('refresh')) {
    const refreshed = await fetch(`${API}/auth/refresh/`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ refresh: localStorage.getItem('refresh') }) })
    if (refreshed.ok) {
      const tokens = await refreshed.json()
      localStorage.setItem('access', tokens.access)
      if (tokens.refresh) localStorage.setItem('refresh', tokens.refresh)
      response = await fetch(`${API}${path}`, { ...fetchOptions, headers: { ...headers, Authorization: `Bearer ${tokens.access}` } })
    }
  }
  if (!response.ok) {
    const data = await response.json().catch(() => ({}))
    const message = typeof data === 'string' ? data : Object.entries(data).map(([k, v]) => `${k === 'detail' ? '' : `${k}: `}${Array.isArray(v) ? v.join(', ') : typeof v === 'string' ? v : JSON.stringify(v)}`).join(' · ')
    throw new Error(message || `Request failed (${response.status})`)
  }
  if (response.status === 204) return null
  return response.json()
}
const rows = data => Array.isArray(data) ? data : data?.results || []
async function allPages(path) {
  const all = []
  let page = 1, hasNext = true
  while (hasNext) {
    const response = await request(`${path}?page_size=100&page=${page}`)
    all.push(...rows(response))
    hasNext = !Array.isArray(response) && Boolean(response.next)
    page += 1
  }
  return all
}
const dateLabel = new Intl.DateTimeFormat('en', { weekday: 'long', month: 'long', day: 'numeric' }).format(new Date())
const formatClock = value => {
  if (!value) return ''
  const [hour, minute] = value.split(':').map(Number)
  return new Date(2000, 0, 1, hour, minute).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })
}

function Brand({ compact = false }) { return <div className={`brand ${compact ? 'brand-compact' : ''}`}><img src="/ielts-camp-logo.svg" alt="IELTS CAMP"/><div><strong>IELTS CAMP</strong><span>EDUCATION CENTER</span></div></div> }
function Icon({ children }) { return <span className="nav-icon" aria-hidden="true">{children}</span> }

function Login({ onLogin }) {
  const [phone, setPhone] = useState(''), [password, setPassword] = useState(''), [busy, setBusy] = useState(false), [error, setError] = useState('')
  async function submit(e) {
    e.preventDefault(); setBusy(true); setError('')
    try { await onLogin(phone, password) } catch (err) { setError(err.message) } finally { setBusy(false) }
  }
  return <main className="login-layout"><section className="login-brand-panel"><div className="login-decoration deco-one"/><div className="login-decoration deco-two"/><Brand/><div className="welcome-copy"><div className="eyebrow light">DREAM · PREPARE · ACHIEVE</div><h1>Your next chapter<br/>starts with English.</h1><p>A better way to manage learning, groups, and attendance at IELTS CAMP.</p></div><div className="login-foot">IELTS CAMP <span>·</span> EDUCATION CENTER</div></section><section className="login-form-side"><div className="login-card"><div className="mobile-brand"><Brand/></div><div className="eyebrow">WELCOME BACK</div><h2>Sign in to your account</h2><p className="muted">Use the phone number and password provided by your center.</p><form onSubmit={submit} className="form-stack"><label>Phone number<div className="input-wrap"><span>☎</span><input required value={phone} onChange={e => setPhone(e.target.value)} placeholder="+998 90 123 45 67" autoComplete="username"/></div></label><label>Password<div className="input-wrap"><span>⌑</span><input required type="password" value={password} onChange={e => setPassword(e.target.value)} placeholder="Enter your password" autoComplete="current-password"/></div></label>{error && <div className="error-box">{error}</div>}<button className="button button-primary button-wide" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}<span>→</span></button></form><div className="login-help">Need access? Contact your education center administrator.</div></div><div className="form-copyright">© {new Date().getFullYear()} IELTS CAMP Education Center</div></section></main>
}

function App() {
  const [user, setUser] = useState(() => { try { return JSON.parse(localStorage.getItem('user')) } catch { return null } })
  const [view, setView] = useState('overview'), [menuOpen, setMenuOpen] = useState(false), [notice, setNotice] = useState('')
  const [data, setData] = useState({ groups: [], students: [], teachers: [], subjects: [] }), [homeSummary, setHomeSummary] = useState(null), [loading, setLoading] = useState(false), [modal, setModal] = useState(null)
  const isAdmin = user?.role === 'admin', firstName = user?.full_name?.split(' ')[0] || 'there'

  const login = async (phone_number, password) => {
    const result = await request('/auth/login/', { method: 'POST', body: JSON.stringify({ phone_number, password }), unauthenticated: true })
    localStorage.setItem('access', result.tokens.access); localStorage.setItem('refresh', result.tokens.refresh); localStorage.setItem('user', JSON.stringify(result.user)); setUser(result.user)
  }
  const logout = async () => {
    try { const refresh = localStorage.getItem('refresh'); if (refresh) await request('/auth/logout/', { method: 'POST', body: JSON.stringify({ refresh }) }) } catch { /* Expired sessions can still be cleared locally. */ }
    localStorage.removeItem('access'); localStorage.removeItem('refresh'); localStorage.removeItem('user'); setUser(null)
  }
  const load = useCallback(async () => {
    if (!user) return
    setLoading(true)
    try {
      const [groups, subjects, students, teachers, home] = await Promise.all([
        request('/groups/?page_size=100'), request('/subjects/?page_size=100'),
        isAdmin ? allPages('/users/students/') : Promise.resolve([]),
        isAdmin ? request('/users/teachers/?page_size=100') : Promise.resolve([]),
        user.role === 'student' ? request('/home/') : Promise.resolve(null),
      ])
      setData({ groups: rows(groups), subjects: rows(subjects), students: rows(students), teachers: rows(teachers) })
      setHomeSummary(home)
    } catch (e) { if (e.message.includes('401') || e.message.toLowerCase().includes('token')) logout(); else setNotice(e.message) }
    finally { setLoading(false) }
  }, [user, isAdmin])
  useEffect(() => { load() }, [load])
  useEffect(() => { if (!notice) return; const t = setTimeout(() => setNotice(''), 5000); return () => clearTimeout(t) }, [notice])
  if (!user) return <Login onLogin={login}/>

  const title = { overview: 'Overview', groups: 'My groups', students: 'Students', teachers: 'Teachers', subjects: 'Subjects', attendance: 'Attendance' }[view]
  const activeGroups = data.groups.filter(g => g.is_active)
  const navigate = key => { setView(key); setMenuOpen(false) }
  const editGroup = async group => {
    try {
      const memberships = await request(`/groups/${group.id}/students/`)
      setModal({ type: 'group', group: { ...group, student_ids: rows(memberships).map(membership => membership.student.id) } })
    } catch (error) { setNotice(error.message) }
  }
  const create = async payload => {
    const endpoint = modal.group
      ? `/groups/${modal.group.id}/`
      : modal.type === 'student' || modal.type === 'teacher' ? '/users/' : `/${modal.type === 'group' ? 'groups' : 'subjects'}/`
    const body = modal.type === 'student' || modal.type === 'teacher' ? { ...payload, role: modal.type } : payload
    await request(endpoint, { method: modal.group ? 'PUT' : 'POST', body: JSON.stringify(body) }); setModal(null); setNotice(modal.group ? 'Group updated successfully.' : 'Saved successfully.'); await load()
  }
  return <div className="app-shell">
    <aside className={`sidebar ${menuOpen ? 'sidebar-open' : ''}`}><Brand/><div className="workspace-label">WORKSPACE</div><nav>{NAV.filter(n => !n.admin || isAdmin).map(item => <button key={item.key} className={`nav-item ${view === item.key ? 'selected' : ''}`} onClick={() => navigate(item.key)}><Icon>{item.icon}</Icon>{item.label}{item.key === 'groups' && <span className="nav-count">{activeGroups.length}</span>}</button>)}</nav><div className="sidebar-bottom"><div className="sidebar-tip"><span className="tip-spark">✦</span><strong>Keep moving forward</strong><p>Every lesson is a step closer to your goal.</p></div><div className="user-row"><div className="avatar">{user.full_name?.[0]?.toUpperCase()}</div><div className="user-meta"><b>{user.full_name}</b><span>{user.role}</span></div><button className="icon-button signout" title="Sign out" onClick={logout}>↪</button></div></div></aside>
    <div className="main-column"><header className="topbar"><button className="mobile-menu" onClick={() => setMenuOpen(!menuOpen)} aria-label="Toggle menu">☰</button><div className="breadcrumb">IELTS CAMP <span>/</span> <b>{title}</b></div><div className="topbar-right"><div className="today-chip"><span className="calendar-icon">▦</span>{dateLabel}</div><div className="avatar avatar-small">{user.full_name?.[0]?.toUpperCase()}</div></div></header>
      <main className="content"><div className="page-heading"><div><div className="eyebrow">{isAdmin ? 'CENTER ADMINISTRATION' : `${user.role.toUpperCase()} PORTAL`}</div><h1>{view === 'overview' ? `Good ${new Date().getHours() < 12 ? 'morning' : new Date().getHours() < 18 ? 'afternoon' : 'evening'}, ${firstName}` : title}<span className="heading-period">{view === 'overview' ? '.' : ''}</span></h1><p>{view === 'overview' ? 'Here’s what’s happening at your center today.' : `Manage ${title.toLowerCase()} at IELTS CAMP.`}</p></div>{isAdmin && <button className="button button-primary" onClick={() => setModal({ type: view === 'students' || view === 'teachers' ? view.slice(0, -1) : view === 'subjects' ? 'subject' : 'group' })}><span>＋</span> {view === 'students' ? 'Add student' : view === 'teachers' ? 'Add teacher' : view === 'subjects' ? 'Add subject' : 'Create group'}</button>}</div>
        {notice && <div className="toast"><span>✓</span>{notice}<button onClick={() => setNotice('')}>×</button></div>}
        {loading && <div className="loading-line"><span/> Updating your workspace…</div>}
        {view === 'overview' && <Overview user={user} data={data} homeSummary={homeSummary} isAdmin={isAdmin} go={navigate} openModal={setModal} onEditGroup={editGroup}/>}
        {view === 'groups' && <Groups groups={data.groups} isAdmin={isAdmin} openModal={setModal} go={navigate} onEditGroup={editGroup}/>}
        {(view === 'students' || view === 'teachers') && <People title={title} people={data[view]} onRefresh={load} isAdmin={isAdmin}/>}
        {view === 'subjects' && <Subjects subjects={data.subjects} isAdmin={isAdmin} openModal={setModal}/>}
        {view === 'attendance' && (user.role === 'student' ? <StudentAttendance groups={activeGroups}/> : <Attendance groups={activeGroups} isAdmin={isAdmin} isTeacher={user.role === 'teacher'}/>)}
        <footer className="page-footer"><span>© {new Date().getFullYear()} IELTS CAMP Education Center</span><span>Dream <i>·</i> Prepare <i>·</i> Achieve</span></footer>
      </main>
    </div>
    {modal && <CreateModal modal={modal} subjects={data.subjects.filter(s => s.is_active)} teachers={data.teachers.filter(t => t.is_active)} students={data.students} onClose={() => setModal(null)} onSubmit={create}/>}
  </div>
}

function Overview({ user, data, homeSummary, isAdmin, go, openModal, onEditGroup }) {
  const groups = data.groups.filter(g => g.is_active)
  if (user.role === 'student' && homeSummary) return <StudentOverview summary={homeSummary} go={go}/>
  return <><section className="hero-card"><div className="hero-lines"/><div className="hero-content"><span className="hero-kicker"><span/> YOUR LEARNING SPACE</span><h2>Big goals are reached<br/>one lesson at a time.</h2><p>Stay focused, show up, and keep building your English confidence.</p><button className="button button-white" onClick={() => go('groups')}>Explore your groups <span>→</span></button></div><div className="hero-art"><div className="hero-orbit orbit-a"/><div className="hero-orbit orbit-b"/><img src="/ielts-camp-logo.svg" alt="IELTS CAMP badge"/></div></section>
    <section className="stats-grid"><Stat label="Active groups" value={groups.length} note="Currently running" icon="▦" accent="red"/><Stat label={isAdmin ? 'Students' : 'My role'} value={isAdmin ? data.students.length : titleRole(user.role)} note={isAdmin ? 'Registered learners' : 'IELTS CAMP member'} icon="♙" accent="blue"/><Stat label={isAdmin ? 'Teachers' : 'Subjects'} value={isAdmin ? data.teachers.length : data.subjects.length} note={isAdmin ? 'Teaching team' : 'Available to study'} icon="♧" accent="gold"/><Stat label="Subjects" value={data.subjects.length} note="Learning pathways" icon="▤" accent="green"/></section>
    <div className="section-heading"><div><h2>Your groups</h2><p>Keep up with the classes on your schedule.</p></div><button className="text-button" onClick={() => go('groups')}>See all groups <span>→</span></button></div>
    {groups.length ? <div className="group-grid">{groups.slice(0, 3).map((group, i) => <GroupCard key={group.id} group={group} index={i} onEdit={isAdmin ? () => onEditGroup(group) : null}/>)}</div> : <Empty title="No groups yet" text="Groups assigned to your account will show up here."/>}
    {isAdmin && <div className="quick-actions"><div><span className="quick-icon">✦</span><div><strong>Build a great learning experience</strong><p>Set up your center with groups, teachers, and students.</p></div></div><button className="button button-outline" onClick={() => openModal({ type: 'group' })}>Create a group <span>＋</span></button></div>}
  </>
}
function titleRole(role) { return role === 'admin' ? 'Admin' : role === 'teacher' ? 'Teacher' : 'Student' }
function StudentOverview({ summary, go }) {
  const student = summary.student || {}, attendance = summary.attendance_summary || {}
  const groups = summary.groups || [], recent = summary.recent_attendance || [], todayClasses = summary.today_classes || []
  const rate = Math.max(0, Math.min(100, Number(attendance.attendance_rate) || 0))
  return <div className="student-home">
    <section className="student-home-banner"><div><span className="eyebrow light">YOUR LEARNING OVERVIEW</span><h2>Make today count, {student.full_name?.split(' ')[0] || 'student'}.</h2><p>Your classes, progress, and attendance at a glance.</p></div><div className="student-home-mark">IC<span>IELTS CAMP</span></div></section>
    <section className="student-home-stats">
      <article><span className="student-stat-label">Attendance rate</span><strong>{rate}%</strong><div className="student-progress"><i style={{ width: `${rate}%` }}/></div><small>Present and late records</small></article>
      <article><span className="student-stat-label">Classes</span><strong>{groups.length}</strong><small>Active learning groups</small></article>
      <article><span className="student-stat-label">Present</span><strong>{attendance.present || 0}</strong><small>Of {attendance.total || 0} recorded lessons</small></article>
      <article><span className="student-stat-label">Absent</span><strong>{attendance.absent || 0}</strong><small>Keep your momentum going</small></article>
    </section>
    <section className="student-home-panel student-today-panel"><div className="student-panel-heading"><div><h2>Today's classes</h2><p>Your schedule for today</p></div><span className="today-class-date">{new Date().toLocaleDateString(undefined, { weekday: 'long', month: 'short', day: 'numeric' })}</span></div>
      {todayClasses.length ? <div className="student-today-list">{todayClasses.map(item => <article key={item.id}><div className="student-today-time"><strong>{formatClock(item.start_time)}</strong><span>{formatClock(item.end_time)}</span></div><div className="student-today-rule"/><div className="student-today-details"><strong>{item.group}</strong><span>{item.subject}{item.teacher?.full_name ? ` · ${item.teacher.full_name}` : ''}</span></div><span className="student-class-icon">▤</span></article>)}</div> : <div className="student-today-empty"><span>◷</span><div><strong>No classes scheduled today</strong><p>Your weekly class times will appear here.</p></div></div>}
    </section>
    <div className="student-home-columns">
      <section className="student-home-panel"><div className="student-panel-heading"><div><h2>My classes</h2><p>Your active learning groups</p></div><button className="text-button" onClick={() => go('groups')}>View groups <span>→</span></button></div>
        {groups.length ? <div className="student-class-list">{groups.slice(0, 4).map(group => <article key={group.id}><div className="student-class-icon">▤</div><div><strong>{group.name}</strong><span>{group.subject?.name || 'Course'}{group.teacher?.full_name ? ` · ${group.teacher.full_name}` : ''}</span></div><b>{group.student_count ?? 0}<small> learners</small></b></article>)}</div> : <Empty title="No classes yet" text="Groups assigned to your account will appear here."/>}
      </section>
      <section className="student-home-panel"><div className="student-panel-heading"><div><h2>Recent attendance</h2><p>Your latest class records</p></div><button className="text-button" onClick={() => go('attendance')}>Full history <span>→</span></button></div>
        {recent.length ? <div className="student-attendance-list">{recent.map(record => <article key={record.id}><span className={`attendance-dot attendance-dot-${record.status}`}/><div><strong>{record.group}</strong><small>{new Date(`${record.date}T00:00:00`).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })}</small></div><b className={`student-status status-${record.status}`}>{record.status}</b></article>)}</div> : <Empty title="No attendance records" text="Your attendance will appear after your first class."/>}
      </section>
    </div>
  </div>
}
function Stat({ label, value, note, icon, accent }) { return <div className="stat-card"><div className={`stat-icon ${accent}`}>{icon}</div><div className="stat-label">{label}</div><strong className="stat-value">{value}</strong><div className="stat-note"><span/> {note}</div></div> }
function GroupCard({ group, index = 0, onEdit }) { const colors = ['coral', 'lavender', 'mint']; return <article className="group-card"><div className={`group-color ${colors[index % colors.length]}`}><span>{group.subject?.name?.slice(0, 1) || 'E'}</span><i>✦</i></div><div className="group-card-body"><div className="group-subject">{group.subject?.name || 'English'}</div><h3>{group.name}</h3><div className="group-info"><span>♙ {group.student_count ?? '—'} students</span>{group.teacher?.full_name && <span>♧ {group.teacher.full_name}</span>}</div><div className="group-card-foot"><span className="status-dot">Active</span>{onEdit ? <button className="group-edit-button" onClick={onEdit} aria-label={`Edit ${group.name}`} title="Edit group">✎ Edit</button> : <span className="arrow-round">↗</span>}</div></div></article> }
function Groups({ groups, isAdmin, openModal, go, onEditGroup }) { const active = groups.filter(g => g.is_active); return <>{active.length ? <div className="group-grid group-grid-full">{active.map((g, i) => <GroupCard group={g} index={i} key={g.id} onEdit={isAdmin ? () => onEditGroup(g) : null}/>)}</div> : <Empty title="No groups to show" text="Ask your administrator to add you to a learning group."/>}{isAdmin && <button className="button button-outline add-card-button" onClick={() => openModal({ type: 'group' })}>＋ Create a group</button>}</> }
function People({ title, people, onRefresh, isAdmin }) { return <section className="panel table-panel"><div className="panel-top"><div><h2>{title} directory</h2><p>{people.length} {title.toLowerCase()} in your center</p></div><button className="icon-button refresh-button" onClick={onRefresh} title="Refresh">↻</button></div>{people.length ? <div className="table-scroll"><table><thead><tr><th>NAME</th><th>PHONE NUMBER</th><th>STATUS</th><th>JOINED</th></tr></thead><tbody>{people.map(person => <tr key={person.id}><td><div className="person-cell"><div className="avatar avatar-table">{person.full_name?.[0]?.toUpperCase()}</div><div><b>{person.full_name}</b><small>#{String(person.id).padStart(4, '0')}</small></div></div></td><td>{person.phone_number}</td><td><span className={`pill ${person.is_active ? 'pill-active' : 'pill-off'}`}><i/>{person.is_active ? 'Active' : 'Inactive'}</span></td><td>{person.created_at ? new Date(person.created_at).toLocaleDateString() : '—'}</td></tr>)}</tbody></table></div> : <Empty title={`No ${title.toLowerCase()} yet`} text={isAdmin ? 'Add your first account to get started.' : 'There is no information available.'}/>}</section> }
function Subjects({ subjects, isAdmin, openModal }) { return <div className="subject-grid">{subjects.map((s, i) => <article className={`subject-card subject-${i % 4}`} key={s.id}><div className="subject-symbol">{['A','文','✎','◎'][i % 4]}</div><div className="subject-topline"><span className={`pill ${s.is_active ? 'pill-active' : 'pill-off'}`}><i/>{s.is_active ? 'Active' : 'Archived'}</span></div><h3>{s.name}</h3><p>{s.description || 'A focused pathway to stronger English skills and higher confidence.'}</p><div className="subject-bottom">IELTS CAMP <span>↗</span></div></article>)}{!subjects.length && <Empty title="No subjects yet" text="Subjects created by your administrator appear here."/>}{isAdmin && <button className="subject-add" onClick={() => openModal({ type: 'subject' })}><span>＋</span><b>Add a subject</b><small>Create a new learning pathway</small></button>}</div> }

function Attendance({ groups, isAdmin, isTeacher }) {
  const [groupId, setGroupId] = useState(groups[0]?.id || ''), [students, setStudents] = useState([]), [marks, setMarks] = useState({}), [date, setDate] = useState(new Date().toISOString().slice(0, 10)), [busy, setBusy] = useState(false), [message, setMessage] = useState('')
  const group = groups.find(g => String(g.id) === String(groupId))
  const refresh = useCallback(async () => { if (!groupId) { setStudents([]); return } try { const result = await request(`/groups/${groupId}/students/`); setStudents(rows(result)); setMarks({}) } catch (e) { setMessage(e.message) } }, [groupId])
  useEffect(() => { refresh() }, [refresh])
  const complete = students.length > 0 && students.every(m => marks[m.student.id])
  const save = async () => { setBusy(true); setMessage(''); try { const records = students.map(m => ({ student: m.student.id, status: marks[m.student.id], note: '' })); await request(`/groups/${groupId}/attendance/`, { method: 'PUT', body: JSON.stringify({ date, records }) }); setMessage('Attendance saved for this class.') } catch (e) { setMessage(e.message) } finally { setBusy(false) } }
    return <div className="attendance-layout"><section className="panel attendance-panel"><div className="panel-top attendance-top"><div><div className="eyebrow">CLASS REGISTER</div><h2>Mark attendance</h2><p>Record how each learner attended the lesson.</p></div><div className="attendance-stamp">✓</div></div><div className="attendance-filters"><label>Learning group<select value={groupId} onChange={e => setGroupId(e.target.value)}>{groups.map(g => <option key={g.id} value={g.id}>{g.name} · {g.subject?.name}</option>)}</select></label><label>Lesson date<input type="date" value={date} max={new Date().toISOString().slice(0, 10)} onChange={e => setDate(e.target.value)}/></label></div>{!groups.length ? <Empty title="No active groups" text="An active group is needed before attendance can be recorded."/> : <><div className="register-head"><div><b>{group?.name}</b><span>{group?.subject?.name} · {students.length} learners</span></div><span className="register-date">{date}</span></div>{students.length ? <div className="register-list">{students.map(m => <div className="register-row" key={m.student.id}><div className="person-cell"><div className="avatar avatar-table">{m.student.full_name?.[0]?.toUpperCase()}</div><div><b>{m.student.full_name}</b><small>{m.student.phone_number}</small></div></div><div className="mark-options">{['present', 'late', 'absent', 'excused'].map(status => <button key={status} className={`mark-option ${marks[m.student.id] === status ? `mark-${status}` : ''}`} onClick={() => setMarks({ ...marks, [m.student.id]: status })}>{status}</button>)}</div></div>)}</div> : <Empty title="No learners in this group" text="Students added to this group will appear here."/>}<div className="attendance-actions">{message && <span className={message.includes('saved') ? 'success-text' : 'error-text'}>{message}</span>}{(isAdmin || isTeacher) && <button className="button button-primary" onClick={save} disabled={!complete || busy}>{busy ? 'Saving…' : 'Save attendance'} <span>✓</span></button>}{students.length > 0 && !complete && <span className="muted-small">Mark each learner to continue.</span>}</div></>}</section><aside className="attendance-note"><span className="note-icon">✦</span><h3>Every day counts</h3><p>Consistent attendance helps learners build confidence and make steady progress.</p><div className="note-rule"/><div className="note-mini"><b>{students.length}</b><span>learners<br/>in this group</span></div></aside></div>
}

function StudentAttendance({ groups }) {
  const [groupId, setGroupId] = useState(groups[0]?.id || ''), [history, setHistory] = useState([]), [error, setError] = useState(''), [loading, setLoading] = useState(false)
  useEffect(() => { setGroupId(groups[0]?.id || '') }, [groups])
  useEffect(() => {
    let alive = true
    if (!groupId) { setHistory([]); return () => { alive = false } }
    setLoading(true); setError('')
    request(`/groups/${groupId}/attendance/?page_size=100`).then(result => { if (alive) setHistory(rows(result)) }).catch(e => { if (alive) setError(e.message) }).finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [groupId])
  const present = history.filter(item => item.status === 'present' || item.status === 'late').length
  return <section className="panel table-panel"><div className="panel-top"><div><div className="eyebrow">YOUR LEARNING RECORD</div><h2>Attendance history</h2><p>Review your recorded attendance by group.</p></div><select className="history-select" value={groupId} onChange={e => setGroupId(e.target.value)}>{groups.map(g => <option key={g.id} value={g.id}>{g.name}</option>)}</select></div>{error && <div className="error-box history-error">{error}</div>}{loading ? <div className="history-loading">Loading attendance…</div> : history.length ? <><div className="history-summary"><strong>{present}<small> attended</small></strong><span>{history.length} recorded lessons</span></div><div className="table-scroll"><table><thead><tr><th>LESSON DATE</th><th>SUBJECT</th><th>STATUS</th><th>NOTE</th></tr></thead><tbody>{history.map(item => <tr key={item.id}><td>{new Date(`${item.date}T00:00:00`).toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' })}</td><td>{groups.find(g => String(g.id) === String(groupId))?.subject?.name || '—'}</td><td><span className={`pill attendance-${item.status}`}><i/>{item.status}</span></td><td>{item.note || '—'}</td></tr>)}</tbody></table></div></> : <Empty title={groups.length ? 'No attendance recorded' : 'No groups yet'} text={groups.length ? 'Your lesson attendance will appear here once it is marked.' : 'Groups assigned to your account will show up here.'}/>}</section>
}

function Empty({ title, text }) { return <div className="empty-state"><div className="empty-art">✦</div><strong>{title}</strong><p>{text}</p></div> }
function CreateModal({ modal, subjects, teachers, students, onClose, onSubmit }) {
  const existingSchedules = modal.group?.schedules || []
  const [form, setForm] = useState(() => ({
    is_active: modal.group?.is_active ?? true,
    name: modal.group?.name || '',
    subject: modal.group?.subject?.id ?? '',
    teacher: modal.group?.teacher?.id ?? '',
    class_start_time: existingSchedules[0]?.start_time?.slice(0, 5) || '09:00',
    class_end_time: existingSchedules[0]?.end_time?.slice(0, 5) || '10:30',
  })), [scheduleDays, setScheduleDays] = useState(() => existingSchedules.map(schedule => schedule.weekday)), [scheduleTimes, setScheduleTimes] = useState(() => Object.fromEntries(existingSchedules.map(schedule => [schedule.weekday, { start_time: schedule.start_time.slice(0, 5), end_time: schedule.end_time.slice(0, 5) }]))), [selectedStudentIds, setSelectedStudentIds] = useState(() => modal.group?.student_ids || []), [studentSearch, setStudentSearch] = useState(''), [busy, setBusy] = useState(false), [error, setError] = useState('')
  const set = (key, val) => setForm({ ...form, [key]: val })
  const spec = modal.group ? ['Edit learning group', 'Update group details and weekly class times'] : { student: ['Add student', 'Create a student account'], teacher: ['Add teacher', 'Create a teacher account'], group: ['Create learning group', 'Set up a new class'], subject: ['Add a subject', 'Create a learning pathway'] }[modal.type]
  const toggleDay = (weekday, checked) => {
    if (checked) {
      setScheduleDays([...scheduleDays, weekday])
      setScheduleTimes({ ...scheduleTimes, [weekday]: { start_time: form.class_start_time, end_time: form.class_end_time } })
    } else {
      setScheduleDays(scheduleDays.filter(day => day !== weekday))
      const next = { ...scheduleTimes }; delete next[weekday]; setScheduleTimes(next)
    }
  }
  const setDayTime = (weekday, key, value) => setScheduleTimes({ ...scheduleTimes, [weekday]: { ...scheduleTimes[weekday], [key]: value } })
  async function submit(e) {
    e.preventDefault(); setError(''); setBusy(true)
    try {
      const body = { ...form }
      if (modal.type === 'group') {
        if (!body.teacher) body.teacher = null
        body.schedules = scheduleDays.map(weekday => ({ weekday, start_time: scheduleTimes[weekday]?.start_time || body.class_start_time || '09:00', end_time: scheduleTimes[weekday]?.end_time || body.class_end_time || '10:30' }))
        body.student_ids = selectedStudentIds
        delete body.class_start_time; delete body.class_end_time
      }
      await onSubmit(body)
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }
  const weekdays = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
  const matchingStudents = students.filter(student => `${student.full_name} ${student.phone_number}`.toLowerCase().includes(studentSearch.trim().toLowerCase()))
  return <div className="modal-backdrop" onMouseDown={e => e.target === e.currentTarget && onClose()}><section className="modal" role="dialog" aria-modal="true"><div className="modal-head"><div><div className="eyebrow">IELTS CAMP</div><h2>{spec[0]}</h2><p>{spec[1]}</p></div><button className="icon-button" onClick={onClose} aria-label="Close">×</button></div><form className="form-stack modal-form" onSubmit={submit}>{(modal.type === 'student' || modal.type === 'teacher') && <><label>Full name<input required value={form.full_name || ''} onChange={e => set('full_name', e.target.value)} placeholder="Full name"/></label><label>Phone number<input required value={form.phone_number || ''} onChange={e => set('phone_number', e.target.value)} placeholder="+998 90 123 45 67"/></label><label>Temporary password<input required minLength="8" type="password" value={form.password || ''} onChange={e => set('password', e.target.value)} placeholder="At least 8 characters"/></label></>}{modal.type === 'subject' && <><label>Subject name<input required value={form.name || ''} onChange={e => set('name', e.target.value)} placeholder="e.g. IELTS Preparation"/></label><label>Description<textarea rows="3" value={form.description || ''} onChange={e => set('description', e.target.value)} placeholder="What will students learn?"/></label></>}{modal.type === 'group' && <><label>Group name<input required value={form.name || ''} onChange={e => set('name', e.target.value)} placeholder="e.g. IELTS Evening A"/></label><label>Subject<select required value={form.subject || ''} onChange={e => set('subject', Number(e.target.value))}><option value="">Select a subject</option>{subjects.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}</select></label><label>Teacher<select value={form.teacher || ''} onChange={e => set('teacher', e.target.value ? Number(e.target.value) : null)}><option value="">Assign later</option>{teachers.map(t => <option key={t.id} value={t.id}>{t.full_name}</option>)}</select></label><div className="schedule-editor"><strong>Class days</strong><div className="schedule-days">{weekdays.map((day, weekday) => <label key={day}><input type="checkbox" checked={scheduleDays.includes(weekday)} onChange={e => toggleDay(weekday, e.target.checked)}/>{day.slice(0, 3)}</label>)}</div>{modal.group ? [...scheduleDays].sort((a, b) => a - b).map(weekday => <div className="schedule-day-row" key={weekday}><b>{weekdays[weekday]}</b><label>Starts<input type="time" required value={scheduleTimes[weekday]?.start_time || '09:00'} onChange={e => setDayTime(weekday, 'start_time', e.target.value)}/></label><label>Ends<input type="time" required value={scheduleTimes[weekday]?.end_time || '10:30'} onChange={e => setDayTime(weekday, 'end_time', e.target.value)}/></label></div>) : <div className="schedule-times"><label>Starts<input type="time" required={scheduleDays.length > 0} value={form.class_start_time || '09:00'} onChange={e => set('class_start_time', e.target.value)}/></label><label>Ends<input type="time" required={scheduleDays.length > 0} value={form.class_end_time || '10:30'} onChange={e => set('class_end_time', e.target.value)}/></label></div>}<small>Select the days this group meets each week.</small></div><div className="student-picker"><div className="student-picker-heading"><strong>Students</strong><span>{selectedStudentIds.length} selected</span></div><input type="search" placeholder="Search by name or phone" value={studentSearch} onChange={e => setStudentSearch(e.target.value)}/><div className="student-picker-list">{matchingStudents.map(student => { const selected = selectedStudentIds.includes(student.id); return <label className="student-option" key={student.id}><input type="checkbox" checked={selected} disabled={!student.is_active && !selected} onChange={e => setSelectedStudentIds(e.target.checked ? [...selectedStudentIds, student.id] : selectedStudentIds.filter(id => id !== student.id))}/><span><b>{student.full_name}</b><small>{student.phone_number}{student.is_active ? '' : ' · Inactive'}</small></span></label> })}{!matchingStudents.length && <div className="student-picker-empty">No students match your search.</div>}</div></div></>}{error && <div className="error-box">{error}</div>}<div className="modal-actions"><button className="button button-outline" type="button" onClick={onClose}>Cancel</button><button className="button button-primary" disabled={busy}>{busy ? 'Saving…' : 'Save'} <span>→</span></button></div></form></section></div>
}

export default App
