/**
 * HNE Zero: Core Client-Side Controller
 * Centralizes Landing, Onboarding, Authentication, Communications, and AI Mentorship flows.
 */

// AUTHENTICATION CONFIGURATION
// Note: Ensure you have <script src="https://accounts.google.com/gsi/client" async defer></script> in your HTML for Google Sign-In
// For direct OAuth, the backend will handle the redirect.
const API_BASE_URL = 'http://localhost:8000'; // Update to your FastAPI server URL
const GOOGLE_CLIENT_ID = 'YOUR_GOOGLE_CLIENT_ID'; // Replace with your actual Google Client ID
const GOOGLE_REDIRECT_URI = `${API_BASE_URL}/api/auth/google/callback`; // Must match your backend redirect URI

// STATE MANAGEMENT
const STATE = {
    currentView: 'landing',
    onboardingStep: 1,
    selectedGoals: [],
    connectedServices: [],
    profile: {
        id: null, // Populated from backend after login/signup
        name: '',
        currentRole: '',
        targetRole: '',
        experience: 4,
        industry: '',
        skills: []
    }, // Populated from the SQLite 'profiles' table via FastAPI
    careerMetrics: null,
    emails: [], // Populated from the backend
    tasks: [], // Populated from the backend
    decisions: [], // Populated from the backend
    isVoiceRecognitionActive: false
};

// WEB AUDIO API GLOBALS for Voice Visualizer
let audioContext = null;
let analyser = null;
let microphone = null;
let animationFrameId = null;
let currentRecognition = null; // To hold the SpeechRecognition instance

// Helper to get the current access token
const getAccessToken = () => localStorage.getItem('app.auth.token');
const getRefreshToken = () => localStorage.getItem('app.auth.refresh_token');

// AUTHENTICATION LOGIC
async function handleLogin() {
    const email = document.getElementById('auth-email').value;
    const password = document.getElementById('auth-password').value;

    if (!email || !password) {
        displayMessage('Please enter your email and password.', 'error');
        return;
    }

    toggleAuthLoading(true);
    try {
        const response = await fetch(`${API_BASE_URL}/api/auth/login`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ email, password }),
        });

        const data = await response.json();

        if (!response.ok) {
            // Backend sends { detail: "..." } on errors
            toggleAuthLoading(false);
            displayMessage(`Login failed: ${data.detail || 'Unknown error'}`, 'error');
            return;
        }

        console.log('Login successful!', data);

        // Persist tokens for authenticated API requests
        localStorage.setItem('app.auth.token', data.access_token);
        localStorage.setItem('app.auth.refresh_token', data.refresh_token);

        // Hydrate STATE from the enriched user object returned by the backend
        if (data.user) {
            STATE.profile.id = data.user.id;
            STATE.profile.name = data.user.full_name || data.user.email || 'User';
            STATE.profile.currentRole = data.user.current_role || STATE.profile.currentRole;
            STATE.profile.targetRole = data.user.target_role || STATE.profile.targetRole;
            STATE.profile.industry = data.user.industry || STATE.profile.industry;
        }

        // Route: skip onboarding if already completed
        if (data.user && data.user.onboarding_completed) {
            await initializeDashboard();
        } else {
            startOnboarding();
        }
    } catch (err) {
        displayMessage(`Login error: ${err.message}`, 'error');
        console.error('Login error:', err);
    } finally {
        toggleAuthLoading(false);
    }
}

async function handleGoogleLogin() {
    showLoadingIndicator();
    try {
        const response = await fetch(`${API_BASE_URL}/api/auth/authorize/google`);
        if (!response.ok) {
            const errorData = await response.json();
            throw new Error(errorData.detail || 'Failed to get Google auth URL.');
        }
        const data = await response.json();
        if (data.url) {
            window.location.href = data.url;
        }
    } catch (err) {
        displayMessage(`Google login error: ${err.message}`, 'error');
        console.error('Google login error:', err);
    } finally { hideLoadingIndicator(); }
}

async function handleSignup() {
    const email = document.getElementById('auth-email').value;
    const password = document.getElementById('auth-password').value;
    const fullName = document.getElementById('auth-fullname')?.value?.trim() || '';

    if (!email || !password) {
        displayMessage('Please enter your email and password.', 'error');
        return;
    }

    if (password.length < 8) {
        displayMessage('Password must be at least 8 characters long.', 'error');
        return;
    }

    toggleAuthLoading(true);
    try {
        const response = await fetch(`${API_BASE_URL}/api/auth/signup`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                email,
                password,
                full_name: fullName || email.split('@')[0]
            }),
        });

        const data = await response.json();

        if (!response.ok) {
            toggleAuthLoading(false);
            displayMessage(`Signup failed: ${data.detail || 'Unknown error'}`, 'error');
            return;
        }

        console.log('Signup successful!', data);

        if (data.access_token) {
            displayMessage('Account created! Taking you to setup...', 'success');
            localStorage.setItem('app.auth.token', data.access_token);
            localStorage.setItem('app.auth.refresh_token', data.refresh_token);
            if (data.user) {
                STATE.profile.id = data.user.id;
                STATE.profile.name = data.user.full_name || data.user.email || 'User';
            }
            startOnboarding();
        } else {
            displayMessage('Signup initiated. Check your email for a verification link.', 'info');
            navigateTo('auth');
        }
    } catch (err) {
        displayMessage(`Signup error: ${err.message}`, 'error');
        console.error('Signup error:', err);
    } finally {
        toggleAuthLoading(false);
    }
}

async function handleGoogleCallback() {
    showLoadingIndicator();
    const urlParams = new URLSearchParams(window.location.search);
    const code = urlParams.get('code');
    const error = urlParams.get('error');

    if (error) {
        displayMessage(`Google OAuth error: ${error}`, 'error');
        navigateTo('auth');
        hideLoadingIndicator();
        return;
    }

    if (code) {
        try {
            const response = await fetch(`${API_BASE_URL}/api/auth/google/callback?code=${code}`, {
                method: 'GET', // Or POST, depending on backend implementation
            });
            const data = await response.json();

            if (!response.ok) {
                displayMessage(`Google login failed: ${data.detail || 'Unknown error'}`, 'error');
                navigateTo('auth');
                return;
            }

            localStorage.setItem('app.auth.token', data.access_token);
            localStorage.setItem('app.auth.refresh_token', data.refresh_token);
            await initializeDashboard(); // Proceed to dashboard or onboarding
        } catch (err) { displayMessage(`Google callback error: ${err.message}`, 'error'); console.error('Google callback error:', err); } finally { hideLoadingIndicator(); }
    }
}

// NAVIGATION ROUTER
function navigateTo(viewId) {
    document.querySelectorAll('.app-section').forEach(section => {
        section.classList.remove('active');
    });

    const target = document.getElementById(`section-${viewId}`);
    if (target) {
        target.classList.add('active');
        STATE.currentView = viewId;
    }
}

// AUTH MODE SWITCHER (login <-> signup)
let _authMode = 'login';

function switchAuthMode(mode) {
    _authMode = mode;
    const isSignup = mode === 'signup';

    // Tab highlight
    document.getElementById('auth-tab-login')?.classList.toggle('active', !isSignup);
    document.getElementById('auth-tab-signup')?.classList.toggle('active', isSignup);

    // Show/hide full name field for signup
    const nameGroup = document.getElementById('auth-name-group');
    if (nameGroup) nameGroup.style.display = isSignup ? 'block' : 'none';

    // Show/hide password strength meter for signup
    const strengthBar = document.getElementById('password-strength-bar');
    if (strengthBar) strengthBar.style.display = isSignup ? 'flex' : 'none';

    // Button label
    const btn = document.getElementById('auth-submit-btn');
    if (btn) btn.textContent = isSignup ? 'Create Account' : 'Sign In';

    // Hint text
    const hint = document.getElementById('auth-switch-hint');
    if (hint) {
        hint.innerHTML = isSignup
            ? `Already have an account? <a href="#" onclick="event.preventDefault(); switchAuthMode('login')">Sign in</a>`
            : `Don't have an account? <a href="#" onclick="event.preventDefault(); switchAuthMode('signup')">Sign up free</a>`;
    }
}

function submitAuthForm() {
    if (_authMode === 'signup') {
        handleSignup();
    } else {
        handleLogin();
    }
}

// ONBOARDING WIZARD LOGIC
function startOnboarding() {
    navigateTo('onboarding');
    updateWizardUI();
}

function updateWizardUI() {
    // Hide all steps
    document.querySelectorAll('.wizard-step').forEach(step => {
        step.classList.remove('active');
    });

    // Show current step
    const currentStepEl = document.getElementById(`wizard-step-${STATE.onboardingStep}`);
    if (currentStepEl) {
        currentStepEl.classList.add('active');
    }

    // Update progress bar
    document.querySelectorAll('.progress-step').forEach((step, idx) => {
        if (idx + 1 < STATE.onboardingStep) {
            step.className = 'progress-step completed';
        } else if (idx + 1 === STATE.onboardingStep) {
            step.className = 'progress-step active';
        } else {
            step.className = 'progress-step';
        }
    });

    // Track bar fill percentage
    const track = document.getElementById('progressTrack');
    if (track) {
        const percent = ((STATE.onboardingStep - 1) / 4) * 100;
        track.style.width = `${percent}%`;
    }

    // Handle step 4 animation trigger
    if (STATE.onboardingStep === 4) {
        setTimeout(() => {
            document.getElementById('metric-fill-1').style.width = '78%';
            document.getElementById('metric-fill-2').style.width = '65%';
            document.getElementById('metric-fill-3').style.width = '80%';
        }, 150);
    }

    // Handle step 5 automation simulation
    if (STATE.onboardingStep === 5) {
        document.getElementById('btn-wizard-prev').style.display = 'none';
        document.getElementById('btn-wizard-next').style.display = 'none';
        runSimulationLoader();
    } else {
        document.getElementById('btn-wizard-prev').style.display = STATE.onboardingStep === 1 ? 'none' : 'block';
        document.getElementById('btn-wizard-next').style.display = 'block';
        document.getElementById('btn-wizard-next').innerText = STATE.onboardingStep === 4 ? 'Complete Setup' : 'Next';
    }
}

function nextWizardStep() {
    const currentStep = STATE.onboardingStep;

    // Validation logic per step
    if (currentStep === 1 && STATE.selectedGoals.length === 0) {
        displayMessage("Please select at least one priority to continue.", 'error');
        return;
    }

    if (currentStep === 3) {
        const currentRole = document.getElementById('setup-current-role')?.value.trim();
        const targetRole = document.getElementById('setup-target-role')?.value.trim();
        const experience = document.getElementById('setup-experience')?.value.trim();
        const industry = document.getElementById('setup-industry')?.value.trim();

        if (!currentRole || !targetRole || !experience || !industry) {
            displayMessage("Please complete all profile information to build your roadmap.", 'error');
            return;
        }

        STATE.profile = { ...STATE.profile, currentRole, targetRole, experience: parseInt(experience), industry };
    }

    if (currentStep === 4) {
        // Skills will be fetched from the backend post-onboarding 
        // and are seeded by the signup process.
        STATE.profile.skills = [];
    }

    if (currentStep < 5) {
        STATE.onboardingStep++;
        updateWizardUI();
    }
}

function prevWizardStep() {
    if (STATE.onboardingStep > 1) {
        STATE.onboardingStep--;
        updateWizardUI();
    }
}

function toggleOption(card) {
    card.classList.toggle('selected');
    const val = card.getAttribute('data-val');
    if (card.classList.contains('selected')) {
        STATE.selectedGoals.push(val);
    } else {
        STATE.selectedGoals = STATE.selectedGoals.filter(item => item !== val);
    }
}

function connectService(btn) {
    if (btn.classList.contains('connected')) {
        btn.classList.remove('connected');
        btn.innerText = 'Connect';
    } else {
        btn.classList.add('connected');
        btn.innerText = 'Connected';
    }
}

function runSimulationLoader() {
    const steps = [
        { id: 'init-step-mail', text: 'Inbox sync configured. 14 critical alerts classified.' },
        { id: 'init-step-task', text: 'Extracted 3 scheduled sprint board requirements.' },
        { id: 'init-step-roadmap', text: 'Created target career roadmaps & gap parameters.' },
        { id: 'finalizing', text: 'Finalizing your personalized workspace...' }
    ];

    let currentIdx = 0;

    function processNext() {
        if (currentIdx < steps.length) {
            const step = steps[currentIdx];
            const el = document.getElementById(step.id);

            if (!el) {
                currentIdx++;
                processNext();
                return;
            }

            setTimeout(() => {
                el.className = 'init-step-item completed';
                el.innerHTML = `<i class="fa-solid fa-circle-check"></i> ${step.text}`;
                currentIdx++;
                processNext();
            }, 1200);
        } else {
            setTimeout(async () => {
                await saveOnboardingData();
                initializeDashboard();
                navigateTo('dashboard');
            }, 800);
        }
    }

    processNext();
}

/**
 * Persists the onboarding state to the SQLite 'profiles' table via FastAPI.
 */
// Persists onboarding state to the backend API
async function saveOnboardingData() {
    const accessToken = getAccessToken();
    if (!accessToken || !STATE.profile.id) {
        displayMessage('Not authenticated. Please log in.', 'error');
        return;
    }

    showLoadingIndicator();
    try {
        const response = await fetch(`${API_BASE_URL}/api/profile/${STATE.profile.id}`, {
            method: 'PATCH',
            headers: {
                'Content-Type': 'application/json',
                'Authorization': `Bearer ${accessToken}`
            },
            body: JSON.stringify({
                full_name: STATE.profile.name,
                current_role: STATE.profile.currentRole,
                target_role: STATE.profile.targetRole,
                experience: STATE.profile.experience,
                industry: STATE.profile.industry,
                selected_goals: STATE.selectedGoals,
                onboarding_completed: true,
                skills: STATE.profile.skills
            })
        });

        if (!response.ok) {
            const errorData = await response.json();
            throw new Error(errorData.detail || 'Failed to save onboarding data.');
        }
        displayMessage('Onboarding data saved successfully!', 'success');
    } catch (err) {
        displayMessage(`Error saving onboarding state: ${err.message}`, 'error');
        console.error('Error saving onboarding data:', err);
    } finally {
        hideLoadingIndicator();
    }
}

// DASHBOARD WORKSPACE BUILDER & ONBOARDING FLOW
async function initializeDashboard() {
    showLoadingIndicator();
    const accessToken = getAccessToken();

    if (!accessToken) {
        displayMessage('No authenticated session found. Please log in.', 'error');
        navigateTo('auth'); // Redirect to auth if no token
        hideLoadingIndicator(); // Ensure loading indicator is hidden
        return;
    }

    try {
        // Fetch current user info from the backend
        const userResponse = await fetch(`${API_BASE_URL}/api/auth/me`, {
            headers: { 'Authorization': `Bearer ${accessToken}` }
        });

        if (!userResponse.ok) {
            const errorData = await userResponse.json();
            throw new Error(errorData.detail || 'Failed to fetch user data.');
        }
        const userData = await userResponse.json();

        STATE.profile.id = userData.id;
        STATE.profile.name = userData.full_name || userData.email || 'User';
        STATE.profile.currentRole = userData.current_role || STATE.profile.currentRole;
        STATE.profile.targetRole = userData.target_role || STATE.profile.targetRole;
        STATE.profile.experience = userData.experience || STATE.profile.experience;
        STATE.profile.industry = userData.industry || STATE.profile.industry;
        STATE.selectedGoals = userData.selected_goals || STATE.selectedGoals;
        STATE.profile.skills = userData.skills || STATE.profile.skills;

        const onboardingCompleted = userData.onboarding_completed;

        if (onboardingCompleted) {
            navigateTo('dashboard');
            updateDashboardUIElements(); // Update UI elements that depend on STATE.profile
            switchTab('focus'); // Set the initial tab after confirming onboarding

            // FETCH REAL DATA IN PARALLEL FOR PERFORMANCE
            await Promise.all([
                refreshTasks(),
                refreshCareerMetrics(),
                refreshDecisions(),
                refreshEmails()
            ]);

            renderFocusTab();
            renderDecisionsTab();
            renderEmailsTab();
            renderTasksTab(); // Start SSE stream after successful dashboard load
            speakGreeting();
        } else {
            STATE.onboardingStep = 1;
            navigateTo('onboarding');
            updateWizardUI();
        }
    } finally {
        hideLoadingIndicator(); // Hide loading after all dashboard data is fetched
    }
}

/**
 * Syncs the local state with real tasks from the database.
 */
async function refreshTasks() {
    const accessToken = getAccessToken();
    try {
        const response = await fetch(`${API_BASE_URL}/api/tasks/`, {
            headers: { 'Authorization': `Bearer ${accessToken}` }
        });
        if (response.ok) {
            const realTasks = await response.json();
            STATE.tasks = realTasks.map(t => ({
                id: t.id,
                title: t.title,
                status: t.status,
                score: t.priority === 'critical' ? '+50 XP' : '+20 XP'
            }));
            renderTasksTab();
            renderFocusTab();
        }
    } catch (e) { console.error("Failed to sync tasks:", e); }
}

/**
 * Syncs the local state with real decisions from the database.
 */
async function refreshDecisions() {
    const accessToken = getAccessToken();
    try {
        const response = await fetch(`${API_BASE_URL}/api/decisions/`, {
            headers: { 'Authorization': `Bearer ${accessToken}` }
        });
        if (response.ok) {
            const realDecisions = await response.json();
            STATE.decisions = realDecisions.map(d => ({
                id: d.id,
                type: d.type,
                title: d.title,
                desc: d.desc,
                reason: d.reason
            }));
            renderDecisionsTab();
        }
    } catch (e) { console.error("Failed to sync decisions:", e); }
}

/**
 * Syncs the local state with real communications from the database.
 */
async function refreshEmails() {
    const accessToken = getAccessToken();
    try {
        const response = await fetch(`${API_BASE_URL}/api/communications/`, {
            headers: { 'Authorization': `Bearer ${accessToken}` }
        });
        if (response.ok) {
            STATE.emails = await response.json();
            renderEmailsTab();
        }
    } catch (e) {
        console.error("Failed to sync emails:", e);
        // If the table doesn't exist or fetch fails, we keep it empty
        STATE.emails = [];
        renderEmailsTab();
    }
}

// Initial call to update dashboard elements after data is loaded
function updateDashboardUIElements() {
    const profileName = document.getElementById('profile-name');
    if (profileName) profileName.innerText = STATE.profile.name;

    const profileRole = document.getElementById('profile-role');
    if (profileRole) profileRole.innerText = STATE.profile.currentRole;

    const briefingUser = document.getElementById('briefing-user');
    if (briefingUser) briefingUser.innerText = STATE.profile.name.split(' ')[0];
}

/**
 * Uses the Web Speech API to read a custom welcome message and overview 
 * of pending tasks using an available female voice model.
 */
function speakGreeting() {
    if (!('speechSynthesis' in window)) return;

    let voices = window.speechSynthesis.getVoices();
    // Handle asynchronous loading of voices in Chromium/Safari browsers
    if (voices.length === 0) {
        window.speechSynthesis.onvoiceschanged = () => {
            window.speechSynthesis.onvoiceschanged = null; // Unbind to prevent loop triggers
            speakGreeting();
        };
        return;
    }

    const userName = STATE.profile.name.split(' ')[0] || 'User';
    const pendingTasksCount = STATE.tasks.filter(t => t.status !== 'completed').length;

    let taskText = 'You have no pending tasks today.';
    if (pendingTasksCount === 1) {
        taskText = 'You have one pending task today.';
    } else if (pendingTasksCount > 1) {
        taskText = `You have ${pendingTasksCount} pending tasks today.`;
    }

    const textToSpeak = `Welcome back, ${userName}. ${taskText} What would you like to do?`;
    const utterance = new SpeechSynthesisUtterance(textToSpeak);

    const femaleVoice = voices.find(v =>
        /\b(female|samantha|zira|google us english|hazel|moira|tessa)\b/i.test(v.name)
    );
    if (femaleVoice) utterance.voice = femaleVoice;

    // Hook into the completion event to chain voice input recording automatically
    // Removed automatic start of voice recognition. Now manually triggered by button.
    // utterance.onend = () => {
    //     console.log('Greeting completed. Initiating voice recognition pipeline...');
    //     startVoiceRecognition();
    // };

    // Speak the greeting
    window.speechSynthesis.speak(utterance);
}

/**
 * Activates the machine microphone using the Web Speech API to register and transcribe 
 * verbal commands right after the user welcome phase.
 */
function startVoiceRecognition() {
    if (currentRecognition) {
        console.log('Voice recognition already active.');
        return;
    }

    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
        displayMessage('Voice recognition is not supported in this browser.', 'error');
        return;
    }

    const recognition = new SpeechRecognition();
    currentRecognition = recognition; // Store the instance
    recognition.continuous = false;
    recognition.lang = 'en-US';
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;

    recognition.onstart = () => {
        STATE.isVoiceRecognitionActive = true;
        updateVoiceRecognitionButtonUI();
        displayMessage('Listening for your command...', 'info', 3000);
        toggleVoiceVisualizer(true); // Show visualizer
        startAudioVisualizer();      // Start audio processing
    };

    recognition.onerror = (event) => {
        console.error('Speech recognition exception encountered:', event.error);
        STATE.isVoiceRecognitionActive = false;
        updateVoiceRecognitionButtonUI();
        toggleVoiceVisualizer(false);
        stopAudioVisualizer();       // Stop audio processing
        currentRecognition = null;
        if (event.error !== 'no-speech') {
            displayMessage(`Voice recognition error: ${event.error}`, 'error');
        }
    };

    recognition.onresult = (event) => {
        STATE.isVoiceRecognitionActive = false;
        updateVoiceRecognitionButtonUI();
        toggleVoiceVisualizer(false);
        stopAudioVisualizer();       // Stop audio processing
        currentRecognition = null;
        const transcript = event.results[0][0].transcript;
        displayMessage(`Voice input captured: "${transcript}"`, 'success');
        handleVoiceCommand(transcript);
    };

    recognition.onend = () => {
        console.log('Speech recognition ended.');
        STATE.isVoiceRecognitionActive = false;
        updateVoiceRecognitionButtonUI();
        toggleVoiceVisualizer(false);
        stopAudioVisualizer();       // Stop audio processing
        currentRecognition = null;
    };

    recognition.start();
}

/**
 * Stops the active voice recognition session.
 */
function stopVoiceRecognition() {
    if (currentRecognition) {
        console.log('Stopping voice recognition.');
        currentRecognition.stop(); // This will trigger onend
        currentRecognition = null;
    }
    STATE.isVoiceRecognitionActive = false;
    updateVoiceRecognitionButtonUI();
    toggleVoiceVisualizer(false);
    stopAudioVisualizer();
}

/**
 * Toggles voice recognition on and off.
 */
function toggleVoiceRecognition() {
    if (STATE.isVoiceRecognitionActive) {
        stopVoiceRecognition();
    } else {
        startVoiceRecognition();
    }
}

/**
 * Translates spoken textual transcripts into localized UI workflow updates.
 */
function handleVoiceCommand(command) {
    const lowerCommand = command.toLowerCase();
    let matched = false;

    if (lowerCommand.includes('task') || lowerCommand.includes('to-do')) {
        switchTab('tasks');
        matched = true;
    } else if (lowerCommand.includes('decision')) {
        switchTab('decisions');
        matched = true;
    } else if (lowerCommand.includes('email') || lowerCommand.includes('communication')) {
        switchTab('emails');
        matched = true;
    } else if (lowerCommand.includes('coach') || lowerCommand.includes('career')) {
        switchTab('career');
        matched = true;
    } else if (lowerCommand.includes('focus')) {
        // If the command is "focus", switch to the focus tab
        switchTab('focus');
        matched = true;
    }

    // Fallback: If no tab matches, treat it as a semantic knowledge query
    if (!matched) {
        runSemanticBrainSearch(command);
    }
}

/**
 * Forwards unmatched voice commands to the RAG-powered semantic search engine.
 */
async function runSemanticBrainSearch(query) {
    const accessToken = getAccessToken();
    try {
        displayMessage('Analyzing your request via Knowledge Brain...', 'info', 3000);
        const response = await fetch(`${API_BASE_URL}/api/brain/search`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Authorization': `Bearer ${accessToken}`
            },
            body: JSON.stringify({
                query: query,
                department: STATE.profile.industry || 'general'
            })
        });

        const data = await response.json();

        if (response.ok) {
            switchTab('brain-search'); // Switch to the new brain search results tab
            renderBrainSearchResults(data.response, data.citations);
        } else {
            displayMessage(`Search failed: ${data.detail || 'Unknown error'}`, 'error');
        }
    } catch (err) {
        console.error('Brain search error:', err);
        displayMessage('Network error while reaching AI Brain.', 'error');
    }
}

/**
 * Renders the AI's synthesized search response and clickable citations
 * into a dedicated results panel.
 */
function renderBrainSearchResults(aiResponse, citations) {
    const outputPanel = document.getElementById('brain-search-output');
    const citationsList = document.getElementById('brain-search-citations');

    if (!outputPanel || !citationsList) {
        console.error('Brain search results panel or citations list not found.');
        return;
    }

    outputPanel.innerHTML = aiResponse; // Display the AI's response
    citationsList.innerHTML = ''; // Clear previous citations

    if (citations && citations.length > 0) {
        citations.forEach(citation => {
            const listItem = document.createElement('li');
            if (citation.storage_url) {
                listItem.innerHTML = `<a href="${citation.storage_url}" target="_blank" rel="noopener noreferrer">${citation.title} (${citation.type})</a>`;
            } else {
                listItem.innerText = `${citation.title} (${citation.type})`;
            }
            citationsList.appendChild(listItem);
        });
        document.getElementById('brain-search-citations-container').style.display = 'block';
    } else {
        document.getElementById('brain-search-citations-container').style.display = 'none';
    }
}

/**
 * Initializes Web Audio API for real-time voice visualization.
 */
async function startAudioVisualizer() {
    try {
        // Request microphone access
        microphone = await navigator.mediaDevices.getUserMedia({ audio: true });
        audioContext = new (window.AudioContext || window.webkitAudioContext)();
        analyser = audioContext.createAnalyser();
        const source = audioContext.createMediaStreamSource(microphone);

        source.connect(analyser);
        analyser.fftSize = 256; // Fast Fourier Transform size (power of 2)
        const bufferLength = analyser.frequencyBinCount; // Half of fftSize
        const dataArray = new Uint8Array(bufferLength); // Array to hold audio data

        const visualizerBars = document.querySelectorAll('#voice-visualizer .voice-wave span');

        function drawVoiceWave() {
            animationFrameId = requestAnimationFrame(drawVoiceWave);

            // Get average amplitude over time domain data
            analyser.getByteTimeDomainData(dataArray);

            let sum = 0;
            for (let i = 0; i < bufferLength; i++) {
                sum += Math.abs(dataArray[i] - 128); // Subtract 128 to center around 0
            }
            const average = sum / bufferLength;

            // Scale average to a height between 8px and 24px (or more for louder sounds)
            // Max average can be 128 (when all samples are 0 or 255)
            const scaledHeight = Math.max(8, Math.min(40, average * 0.3)); // Adjust multiplier for sensitivity

            visualizerBars.forEach((bar, index) => {
                // Apply a slight variation for a more organic look
                const height = scaledHeight * (1 + (Math.sin(Date.now() / 200 + index) * 0.1));
                bar.style.height = `${height}px`;
                bar.style.opacity = `${0.5 + (height / 40) * 0.5}`; // Opacity based on height
            });
        }

        drawVoiceWave();
    } catch (err) {
        console.error('Error accessing microphone for visualizer:', err);
        displayMessage('Microphone access denied or error for visualizer.', 'error');
        toggleVoiceVisualizer(false);
        stopAudioVisualizer();
    }
}

/**
 * Stops Web Audio API processing and cleans up resources.
 */
function stopAudioVisualizer() {
    if (animationFrameId) {
        cancelAnimationFrame(animationFrameId);
        animationFrameId = null;
    }
    if (microphone) {
        microphone.getTracks().forEach(track => track.stop());
        microphone = null;
    }
    if (audioContext) {
        audioContext.close().then(() => {
            audioContext = null;
            analyser = null;
        });
    }
    // Reset visualizer bars to default state if they are still visible
    document.querySelectorAll('#voice-visualizer .voice-wave span').forEach(bar => {
        bar.style.height = '8px';
        bar.style.opacity = '0.6';
    });
}

/**
 * Injects CSS for the voice visualizer into the document head.
 */
function setupVisualizerStyles() {
    const style = document.createElement('style');
    style.innerHTML = `
        .voice-visualizer-overlay {
            position: fixed;
            bottom: 40px;
            left: 50%;
            transform: translateX(-50%);
            background: rgba(15, 23, 42, 0.95);
            padding: 12px 24px;
            border-radius: 100px;
            border: 1px solid var(--accent-purple);
            display: none;
            align-items: center;
            gap: 16px;
            z-index: 10000;
            box-shadow: 0 10px 30px -10px rgba(0, 0, 0, 0.5), 0 0 20px rgba(139, 92, 246, 0.3);
            backdrop-filter: blur(8px);
            transition: all 0.3s ease;
        }
        .voice-visualizer-overlay p { color: white; margin: 0; font-size: 14px; font-weight: 600; letter-spacing: 0.5px; }
        .voice-wave { display: flex; align-items: center; gap: 4px; height: 24px; }
        .voice-wave span {
            width: 4px; /* Base width */
            height: 8px; /* Base height, will be overridden by JS */
            background: var(--accent-purple);
            border-radius: 4px;
    `;
    document.head.appendChild(style);
}

/**
 * Creates and appends the voice recognition toggle button to the UI.
 */
function setupVoiceRecognitionButton() {
    const voiceControlContainer = document.getElementById('voice-control-container');
    if (!voiceControlContainer) return;

    let button = document.getElementById('toggle-voice-recognition-btn');
    if (!button) {
        button = document.createElement('button');
        button.id = 'toggle-voice-recognition-btn';
        button.className = 'btn btn-secondary voice-toggle-btn';
        voiceControlContainer.appendChild(button);
    }
    button.onclick = toggleVoiceRecognition;
    updateVoiceRecognitionButtonUI(); // Set initial state
}

/**
 * Toggles the visibility of the audio wave animation overlay.
 */
function toggleVoiceVisualizer(show) {
    let visualizer = document.getElementById('voice-visualizer');
    if (show) {
        if (!visualizer) {
            visualizer = document.createElement('div');
            visualizer.id = 'voice-visualizer';
            visualizer.className = 'voice-visualizer-overlay';
            visualizer.innerHTML = '<div class="voice-wave"><span></span><span></span><span></span><span></span><span></span></div><p>Listening...</p>';
            document.body.appendChild(visualizer);
        }
        visualizer.style.display = 'flex';
    } else if (visualizer) {
        visualizer.style.display = 'none';
    }
}

/**
 * Updates the UI of the voice recognition toggle button.
 */
function updateVoiceRecognitionButtonUI() {
    const button = document.getElementById('toggle-voice-recognition-btn');
    if (button) {
        if (STATE.isVoiceRecognitionActive) {
            button.innerHTML = '<i class="fa-solid fa-microphone-slash"></i> Stop Listening';
            button.classList.add('active');
        } else {
            button.innerHTML = '<i class="fa-solid fa-microphone"></i> Start Voice AI';
            button.classList.remove('active');
        }
    }
}

function switchTab(tabId) {
    document.querySelectorAll('.menu-item').forEach(item => {
        item.classList.remove('active');
    });

    document.querySelectorAll('.tab-content').forEach(tab => {
        tab.style.display = 'none';
    });

    // Activate the correct menu item
    const menuItem = document.querySelector(`.menu-item[onclick="switchTab('${tabId}')"]`);
    if (menuItem) menuItem.classList.add('active');

    const targetTab = document.getElementById(`tab-${tabId}`);
    if (targetTab) {
        targetTab.style.display = 'block';
    }

    // Set headers
    const labels = {
        focus: 'Today\'s Focus',
        decisions: 'Decision Center',
        emails: 'Communications Hub',
        tasks: 'Smart To-Do',
        career: 'Career Coach',
        'brain-search': 'AI Knowledge Search' // New label for the brain search tab
    };
    const tabLabel = document.getElementById('currentTabLabel');
    if (tabLabel) {
        tabLabel.innerText = labels[tabId] || 'Workspace';
    }
}

// COMPONENT RENDERING
function renderFocusTab() {
    const list = document.getElementById('focus-priorities-list');
    if (!list) return;
    list.innerHTML = '';

    // Take top tasks & communications
    STATE.tasks.forEach(t => {
        list.innerHTML += `
            <div class="todo-item">
                <div class="todo-left">
                    <input type="checkbox" onclick="toggleTaskStatus('${t.id}')">
                    <span class="todo-text">${t.title}</span>
                </div>
                <span class="todo-score-badge">${t.score}</span>
            </div>
        `;
    });
}

function renderDecisionsTab() {
    const feed = document.getElementById('decision-intelligence-feed');
    if (!feed) return;
    feed.innerHTML = '';

    STATE.decisions.forEach(d => {
        const icon = d.type === 'risk' ? 'fa-triangle-exclamation' : (d.type === 'opportunity' ? 'fa-sparkles' : 'fa-check');
        feed.innerHTML += `
            <div class="decision-item">
                <div class="decision-icon ${d.type}"><i class="fa-solid ${icon}"></i></div>
                <div class="decision-details">
                    <h4>${d.title}</h4>
                    <p>${d.desc}</p>
                    <span class="decision-reasoning">AI Reason: ${d.reason}</span>
                </div>
            </div>
        `;
    });
}

function renderEmailsTab() {
    const feed = document.getElementById('email-inbox-feed');
    if (!feed) return;
    feed.innerHTML = '';

    STATE.emails.forEach(email => {
        feed.innerHTML += `
            <div class="email-hub-item">
                <div class="email-item-header">
                    <span class="email-sender">${email.sender}</span>
                    <span class="email-time">${email.time}</span>
                </div>
                <div class="email-subject">${email.subject}</div>
                <p class="email-snippet">${email.snippet}</p>
                <div class="email-actions">
                    <span class="urgency-badge ${email.urgency}">${email.urgency}</span>
                    <button class="btn btn-primary" style="padding: 6px 14px; font-size:12px;" onclick="openDraftModal('${email.id}')">
                        <i class="fa-solid fa-wand-magic-sparkles"></i> Draft Response
                    </button>
                </div>
            </div>
        `;
    });
}

function renderTasksTab() {
    const list = document.getElementById('full-tasks-list');
    if (!list) return;
    list.innerHTML = '';

    STATE.tasks.forEach(t => {
        list.innerHTML += `
            <div class="todo-item">
                <div class="todo-left">
                    <input type="checkbox" ${t.status === 'completed' ? 'checked' : ''} onclick="toggleTaskStatus('${t.id}')">
                    <span class="todo-text" style="${t.status === 'completed' ? 'text-decoration: line-through; color: var(--text-dim);' : ''}">${t.title}</span>
                </div>
                <div class="todo-right" style="display: flex; align-items: center; gap: 12px;">
                    <span class="todo-score-badge">${t.score}</span>
                    <button class="btn-icon-delete" onclick="deleteTask('${t.id}')" title="Delete Task" style="background:none; border:none; color:var(--text-dim); cursor:pointer;">
                        <i class="fa-solid fa-trash-can"></i>
                    </button>
                </div>
            </div>
        `;
    });
}

// API call to fetch career metrics from the backend
async function refreshCareerMetrics() {
    const accessToken = getAccessToken(); // Retrieve token
    if (!accessToken || !STATE.profile.id) {
        console.error('No access token or user ID found for career metrics.');
        return;
    }

    try {
        const response = await fetch(`${API_BASE_URL}/api/career/metrics/${STATE.profile.id}?dept=${STATE.profile.industry}`, {
            method: 'GET',
            headers: {
                'Authorization': `Bearer ${accessToken}`,
                'Content-Type': 'application/json'
            }
        });

        if (!response.ok) {
            const errorData = await response.json();
            throw new Error(errorData.detail || `HTTP error! status: ${response.status}`);
        }

        STATE.careerMetrics = await response.json();
        console.log('Fetched career metrics:', STATE.careerMetrics);
        renderCareerTab(); // Re-render career tab with new data
    } catch (error) {
        // The displayMessage is already called in the catch block
        console.error('Error fetching career metrics:', error);
        displayMessage(`Failed to load career metrics: ${error.message}`, 'error');
        STATE.careerMetrics = null;
        renderCareerTab();
    } finally {
        hideLoadingIndicator();
    }
}

function renderCareerTab() {
    const details = document.getElementById('career-coaching-details');
    const certs = document.getElementById('recommended-certifications');

    if (details) {
        details.innerHTML = ''; // Clear previous content
        if (STATE.careerMetrics) {
            details.innerHTML += `
                <div class="career-banner">
                    <div class="career-progress-info">
                        <h4>Role Progression Roadmap</h4>
                        <p>Objective path: <strong>${STATE.profile.currentRole}</strong> to <strong>${STATE.profile.targetRole}</strong></p>
                    </div>
                </div>
                <h4 style="margin-bottom:12px; font-size:14px;">Identified Skill Competence Gaps:</h4>
            `;
            STATE.careerMetrics.skills.forEach(skill => {
                details.innerHTML += `
                    <div class="metric-bar-group" style="margin-top: 10px;">
                        <div class="metric-header"><span>${skill.name}</span><span>${skill.level}%</span></div>
                        <div class="metric-track"><div class="metric-fill" style="width: ${skill.level}%;"></div></div>
                    </div>
                `;
            });
            details.innerHTML += `<button class="btn btn-primary" style="margin-top: 20px;" onclick="refreshCareerMetrics()">Refresh Metrics</button>`;
        } else {
            details.innerHTML = '<p>Loading career metrics...</p>';
        }
    }

    if (certs) {
        certs.innerHTML = ''; // Clear previous content
        if (STATE.careerMetrics && STATE.careerMetrics.learning_pathway) {
            STATE.careerMetrics.learning_pathway.forEach(item => {
                certs.innerHTML += `
                    <div class="email-hub-item" style="border-left: 3px solid var(--accent-purple);">
                        <div style="font-weight:600; font-size:13px; margin-bottom:4px;">${item.title}</div>
                        <p style="font-size:11px; color:var(--text-secondary);">${item.details}</p>
                    </div>
                `;
            });
        } else {
            certs.innerHTML = '<p>No recommendations yet.</p>';
        }
    }
}

// INTERACTIVE BUTTON HANDLERS
let currentEmailId = null;

function openDraftModal(emailId) {
    currentEmailId = emailId;
    const email = STATE.emails.find(e => e.id === emailId);
    if (email) {
        document.getElementById('draftText').innerText = email.draft;
        document.getElementById('draft-modal').style.display = 'flex';
    }
}

function closeDraftModal() {
    document.getElementById('draft-modal').style.display = 'none';
}

async function sendMockDraft() {
    const accessToken = getAccessToken();
    try {
        // In a real scenario, this would POST to a /api/communications/respond endpoint
        const response = await fetch(`${API_BASE_URL}/api/communications/${currentEmailId}/respond`, {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${accessToken}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ draft: document.getElementById('draftText').innerText })
        });

        displayMessage('AI Response Draft sent successfully!', 'success');
        closeDraftModal();
        STATE.emails = STATE.emails.filter(e => e.id !== currentEmailId);
        renderEmailsTab();
    } catch (e) {
        displayMessage('Failed to send draft.', 'error');
    }
}

async function toggleTaskStatus(taskId) {
    const task = STATE.tasks.find(t => t.id === taskId);
    if (task) {
        task.status = task.status === 'completed' ? 'pending' : 'completed';

        // Persist change to backend
        const accessToken = getAccessToken();
        try {
            await fetch(`${API_BASE_URL}/api/tasks/${taskId}`, {
                method: 'PATCH',
                headers: {
                    'Authorization': `Bearer ${accessToken}`,
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({ status: task.status })
            });
        } catch (e) {
            console.error("Failed to persist task status:", e);
        }

        renderTasksTab();
        renderFocusTab();
    }
}

async function deleteTask(taskId) {
    if (!confirm('Are you sure you want to remove this task?')) return;

    const accessToken = getAccessToken();
    try {
        const response = await fetch(`${API_BASE_URL}/api/tasks/${taskId}`, {
            method: 'DELETE',
            headers: {
                'Authorization': `Bearer ${accessToken}`
            }
        });

        if (response.ok) {
            STATE.tasks = STATE.tasks.filter(t => t.id !== taskId);
            renderTasksTab();
            renderFocusTab();
            displayMessage('Task deleted successfully.', 'success');
        } else {
            displayMessage('Failed to delete task from server.', 'error');
        }
    } catch (e) {
        console.error("Delete task failed:", e);
        displayMessage('Error connecting to backend.', 'error');
    }
}

function triggerAISort() {
    // Show quick sorting highlight effect
    const listItems = document.querySelectorAll('#full-tasks-list .todo-item');
    listItems.forEach(item => {
        item.style.borderColor = 'var(--accent-purple)';
        item.style.boxShadow = '0 0 10px rgba(139, 92, 246, 0.2)';
    });

    setTimeout(() => {
        // Sort tasks by score/priority value mock
        STATE.tasks.sort((a, b) => b.score.localeCompare(a.score));
        renderTasksTab();
    }, 600);
}

async function handleLogout() {
    const accessToken = getAccessToken();
    if (!accessToken) {
        displayMessage('No active session to log out from.', 'info');
        navigateTo('landing');
        return;
    }

    showLoadingIndicator();
    try {
        const response = await fetch(`${API_BASE_URL}/api/auth/logout`, {
            method: 'POST',
            headers: { 'Authorization': `Bearer ${accessToken}` }
        });
        if (!response.ok) {
            const errorData = await response.json();
            throw new Error(errorData.detail || 'Logout failed on server.');
        } else {
            localStorage.removeItem('app.auth.token'); // Clear the stored token
            localStorage.removeItem('app.auth.refresh_token');
            displayMessage('You have been logged out successfully.', 'success');
            navigateTo('landing');
        }
    } catch (error) {
        displayMessage(`An unexpected error occurred during logout: ${error.message}`, 'error');
        console.error('Unexpected logout error:', error);
    } finally {
        hideLoadingIndicator();
    }
}

// --- Loading Indicator ---
function showLoadingIndicator() {
    let overlay = document.getElementById('loading-overlay');
    if (!overlay) {
        overlay = document.createElement('div');
        overlay.id = 'loading-overlay';
        overlay.style.cssText = `
            position: fixed; inset: 0; background: rgba(7,7,10,0.7);
            display: flex; align-items: center; justify-content: center;
            z-index: 99999; backdrop-filter: blur(4px);
        `;
        overlay.innerHTML = '<div style="width:48px;height:48px;border:4px solid rgba(255,255,255,0.1);border-top:4px solid #8b5cf6;border-radius:50%;animation:spin 0.8s linear infinite;"></div>';
        document.body.appendChild(overlay);
    }
    overlay.style.display = 'flex';
}

function hideLoadingIndicator() {
    const overlay = document.getElementById('loading-overlay');
    if (overlay) overlay.style.display = 'none';
}

// --- User-Friendly Message Display ---
function displayMessage(message, type = 'info', duration = 5000) {
    const messageArea = document.getElementById('app-messages');
    if (!messageArea) {
        console.error('Message area not found. Cannot display user message:', message);
        return;
    }

    const messageBox = document.createElement('div');
    messageBox.className = `message-box message-box--${type}`;
    messageBox.innerHTML = `
        <span class="message-text">${message}</span>
        <button class="message-close-btn" onclick="this.parentElement.remove()">&times;</button>
    `;

    messageArea.appendChild(messageBox);

    // Automatically remove the message after 'duration' milliseconds
    setTimeout(() => {
        messageBox.classList.add('fade-out');
        messageBox.addEventListener('transitionend', () => messageBox.remove());
    }, duration);
}

function toggleAuthLoading(isLoading) {
    const authCard = document.querySelector('.auth-card');
    if (!authCard) return;

    let spinner = authCard.querySelector('.auth-spinner-overlay');

    if (isLoading) {
        if (!spinner) {
            spinner = document.createElement('div');
            spinner.className = 'auth-spinner-overlay';
            spinner.innerHTML = '<div class="spinner"></div>';
            authCard.appendChild(spinner);
        }
        spinner.style.display = 'flex';
    } else if (spinner) {
        spinner.style.display = 'none';
    }
}

/**
 * Real-time password strength evaluation and visual feedback.
 */
function updatePasswordStrength(password) {
    const fill = document.getElementById('strength-fill');
    const label = document.getElementById('strength-label');
    if (!fill || !label) return;

    let score = 0;
    if (password.length >= 8) score++;
    if (password.length >= 12) score++;
    if (/[A-Z]/.test(password)) score++;
    if (/[0-9]/.test(password)) score++;
    if (/[^A-Za-z0-9]/.test(password)) score++;

    const levels = [
        { width: '10%', color: '#f43f5e', text: 'Too weak' },
        { width: '25%', color: '#f59e0b', text: 'Weak' },
        { width: '50%', color: '#f59e0b', text: 'Fair' },
        { width: '75%', color: '#10b981', text: 'Strong' },
        { width: '90%', color: '#10b981', text: 'Very strong' },
        { width: '100%', color: '#059669', text: 'Excellent' },
    ];

    const level = levels[Math.min(score, levels.length - 1)];
    fill.style.width = password.length === 0 ? '0%' : level.width;
    fill.style.background = level.color;
    label.textContent = password.length === 0 ? '' : level.text;
    label.style.color = level.color;
}

// --- Keyboard Shortcut Handling ---
function handleKeyboardShortcut(event) {
    // Prevent default browser shortcuts for our custom ones
    if (event.ctrlKey || event.metaKey) { // Use Ctrl for Windows/Linux, Meta (Command) for Mac
        switch (event.code) {
            case 'Space': // Ctrl + Space to toggle voice recognition
                event.preventDefault();
                toggleVoiceRecognition();
                break;
            case 'Digit1': // Ctrl + 1 for Focus tab
                event.preventDefault();
                switchTab('focus');
                break;
            case 'Digit2': // Ctrl + 2 for Decisions tab
                event.preventDefault();
                switchTab('decisions');
                break;
            case 'Digit3': // Ctrl + 3 for Emails tab
                event.preventDefault();
                switchTab('emails');
                break;
            case 'Digit4': // Ctrl + 4 for Tasks tab
                event.preventDefault();
                switchTab('tasks');
                break;
            case 'Digit5': // Ctrl + 5 for Career tab
                event.preventDefault();
                switchTab('career');
                break;
            // Add more shortcuts for other tabs if needed, e.g., Ctrl + 6 for brain-search
        }
    }
}

// --- SSE Notification Handling (moved from index.html script block) ---
// This function is now defined here to be accessible by the SSE event listener
// and to keep all JS logic in app.js

// Initial setup when the page loads
document.addEventListener('DOMContentLoaded', async () => {
    setupVisualizerStyles();
    setupVoiceRecognitionButton();
    document.addEventListener('keydown', handleKeyboardShortcut);

    if (window.location.pathname === '/auth/callback') {
        // Handle Google OAuth redirect callback
        await handleGoogleCallback();
    } else if (getAccessToken()) {
        // Only auto-initialize dashboard if a token already exists
        await initializeDashboard();
    } else {
        // No session — show the landing page (already active by default)
        navigateTo('landing');
    }
});

// SSE Stream Initialization function
function startSSEStream(userAccessToken) {
    // Close existing EventSource if any
    if (window.currentEventSource) {
        window.currentEventSource.close();
        console.log('Closed existing SSE connection.');
    }

    if (userAccessToken) {
        const eventSource = new EventSource(`${API_BASE_URL}/api/workflows/notifications/stream?access_token=${userAccessToken}`);
        window.currentEventSource = eventSource; // Store reference to the current EventSource

        eventSource.onopen = (event) => {
            console.log('SSE connection opened:', event);
            displayMessage('Connected to real-time updates.', 'success', 3000);
        };

        eventSource.onmessage = (event) => {
            console.log('Received SSE message:', event.data);
            try {
                const data = JSON.parse(event.data);
                displayNotification(data);
            } catch (e) {
                console.error('Error parsing SSE message JSON:', e);
                displayMessage('Error processing real-time update.', 'error');
            }
        };

        eventSource.onerror = (error) => {
            console.error('SSE error:', error);
            displayMessage('Real-time connection lost. Attempting to reconnect...', 'error');
            // Reconnection logic can be added here if desired, e.g., setTimeout(startSSEStream, 5000, userAccessToken);
        };
    } else {
        console.warn("No access token found. SSE stream will not be established.");
        displayMessage("Real-time updates unavailable. Please log in.", 'info');
    }
}

// The displayNotification function (from index.html) should also be moved here
function displayNotification(data) {
    const notificationsArea = document.getElementById('notifications-area');
    if (notificationsArea) {
        const notificationElement = document.createElement('div');
        notificationElement.className = 'notification-item'; // Assuming you have CSS for this
        notificationElement.innerHTML = `
            <h4>${data.title}</h4>
            <p>${data.desc}</p>
            <pre>${data.content}</pre>
            <small>ID: ${data.id}</small>
        `;
        notificationsArea.prepend(notificationElement); // Add new notifications at the top
        displayMessage(`New Approval: ${data.title}`, 'info'); // Also show a general message
    } else {
        console.warn('Notifications area not found. Data:', data);
        displayMessage(`New update received: ${data.title}`, 'info');
    }
}
