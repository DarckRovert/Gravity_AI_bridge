/* ==========================================================================
   GRAVITY AI - Interactive Scripts (Lemonade Vulkan + Modular Kernel)
   Particle Canvas, Command Line Simulator, Multi-Agent Arena, Watchdog, HITL
   ========================================================================== */

document.addEventListener('DOMContentLoaded', () => {

    // ==========================================
    // 1. GRAVITY PARTICLES BACKGROUND CANVAS
    // ==========================================
    const canvas = document.getElementById('gravity-bg');
    if (canvas) {
        const ctx = canvas.getContext('2d');
        let particles = [];
        const particleCount = 75;
        let mouse = { x: null, y: null, active: false };

        // Resize handler
        const resizeCanvas = () => {
            canvas.width = window.innerWidth;
            canvas.height = window.innerHeight;
        };
        resizeCanvas();
        window.addEventListener('resize', resizeCanvas);

        // Particle Class
        class Particle {
            constructor() {
                this.reset();
            }

            reset() {
                this.x = Math.random() * canvas.width;
                this.y = Math.random() * canvas.height;
                this.size = Math.random() * 2.5 + 0.5;
                this.baseXSpeed = Math.random() * 0.4 - 0.2;
                this.baseYSpeed = Math.random() * 0.4 - 0.2;
                this.vx = this.baseXSpeed;
                this.vy = this.baseYSpeed;
                this.color = `rgba(139, 92, 246, ${Math.random() * 0.3 + 0.15})`; // violet accent
            }

            update() {
                // Gravity attraction center
                let targetX = mouse.active ? mouse.x : canvas.width / 2;
                let targetY = mouse.active ? mouse.y : canvas.height / 2;
                
                let dx = targetX - this.x;
                let dy = targetY - this.y;
                let distance = Math.sqrt(dx * dx + dy * dy);

                // Attraction force logic
                if (distance < 300) {
                    let force = (300 - distance) / 3000;
                    this.vx += (dx / distance) * force * 0.5;
                    this.vy += (dy / distance) * force * 0.5;
                } else {
                    // Return slowly to base speed
                    this.vx += (this.baseXSpeed - this.vx) * 0.02;
                    this.vy += (this.baseYSpeed - this.vy) * 0.02;
                }

                // Speed capping
                const maxSpeed = 1.5;
                let speed = Math.sqrt(this.vx * this.vx + this.vy * this.vy);
                if (speed > maxSpeed) {
                    this.vx = (this.vx / speed) * maxSpeed;
                    this.vy = (this.vy / speed) * maxSpeed;
                }

                this.x += this.vx;
                this.y += this.vy;

                // Bounce at edges
                if (this.x < 0 || this.x > canvas.width) { this.vx *= -1; this.x = Math.max(0, Math.min(this.x, canvas.width)); }
                if (this.y < 0 || this.y > canvas.height) { this.vy *= -1; this.y = Math.max(0, Math.min(this.y, canvas.height)); }
            }

            draw() {
                ctx.beginPath();
                ctx.arc(this.x, this.y, this.size, 0, Math.PI * 2);
                ctx.fillStyle = this.color;
                ctx.fill();
            }
        }

        // Initialize particles
        for (let i = 0; i < particleCount; i++) {
            particles.push(new Particle());
        }

        // Track Mouse
        window.addEventListener('mousemove', (e) => {
            mouse.x = e.clientX;
            mouse.y = e.clientY;
            mouse.active = true;
        });

        window.addEventListener('mouseleave', () => {
            mouse.active = false;
        });

        // Animation Loop
        const animate = () => {
            ctx.clearRect(0, 0, canvas.width, canvas.height);
            
            // Draw a subtle nebula in the center or at mouse position
            let glowX = mouse.active ? mouse.x : canvas.width / 2;
            let glowY = mouse.active ? mouse.y : canvas.height / 2;
            let grad = ctx.createRadialGradient(glowX, glowY, 50, glowX, glowY, 320);
            grad.addColorStop(0, 'rgba(168, 85, 247, 0.07)'); // purple glow
            grad.addColorStop(0.5, 'rgba(6, 182, 212, 0.03)'); // cyan glow
            grad.addColorStop(1, 'transparent');
            ctx.fillStyle = grad;
            ctx.fillRect(0, 0, canvas.width, canvas.height);

            // Draw interactive quantum constellation lines between close particles
            for (let i = 0; i < particles.length; i++) {
                for (let j = i + 1; j < particles.length; j++) {
                    let dx = particles[i].x - particles[j].x;
                    let dy = particles[i].y - particles[j].y;
                    let dist = Math.sqrt(dx * dx + dy * dy);
                    
                    if (dist < 115) {
                        // Fade alpha based on distance
                        let alpha = ((115 - dist) / 115) * 0.12;
                        
                        // Amplify glow if connection is near cursor (gravitational excitation)
                        if (mouse.active) {
                            let midX = (particles[i].x + particles[j].x) / 2;
                            let midY = (particles[i].y + particles[j].y) / 2;
                            let mdx = mouse.x - midX;
                            let mdy = mouse.y - midY;
                            let mdist = Math.sqrt(mdx * mdx + mdy * mdy);
                            if (mdist < 180) {
                                alpha += ((180 - mdist) / 180) * 0.22;
                            }
                        }
                        
                        ctx.beginPath();
                        ctx.moveTo(particles[i].x, particles[i].y);
                        ctx.lineTo(particles[j].x, particles[j].y);
                        
                        // Cyberpunk linear gradient for connection lines
                        let lineGrad = ctx.createLinearGradient(particles[i].x, particles[i].y, particles[j].x, particles[j].y);
                        lineGrad.addColorStop(0, `rgba(168, 85, 247, ${alpha * 0.8})`);
                        lineGrad.addColorStop(1, `rgba(6, 182, 212, ${alpha})`);
                        
                        ctx.strokeStyle = lineGrad;
                        ctx.lineWidth = 0.75;
                        ctx.stroke();
                    }
                }
            }

            // Update & Draw particles
            particles.forEach(p => {
                p.update();
                p.draw();
            });

            requestAnimationFrame(animate);
        };
        animate();
    }


    // ==========================================
    // 2. INTERACTIVE TERMINAL "GRAVITY CLI"
    // ==========================================
    const termInput = document.getElementById('terminal-input');
    const termScreen = document.getElementById('terminal-screen');
    const termInputRow = termInput?.parentElement;

    if (termInput && termScreen) {
        // Stream text writer
        const writeToTerminal = (lines, speed = 15, callback = null) => {
            let lineIdx = 0;

            const printLine = () => {
                if (lineIdx >= lines.length) {
                    // Bring input row back down
                    if (termInputRow) {
                        termScreen.appendChild(termInputRow);
                        termInput.focus();
                    }
                    termScreen.scrollTop = termScreen.scrollHeight;
                    if (callback) callback();
                    return;
                }

                const lineData = lines[lineIdx];
                const lineDiv = document.createElement('div');
                lineDiv.className = `terminal-line ${lineData.type || ''}`;
                termScreen.insertBefore(lineDiv, termInputRow);

                let charIdx = 0;
                const text = lineData.text;

                const printChar = () => {
                    if (charIdx >= text.length) {
                        lineIdx++;
                        termScreen.scrollTop = termScreen.scrollHeight;
                        setTimeout(printLine, 100);
                        return;
                    }
                    
                    // Simple HTML entity escape to avoid rendering HTML inside streaming text
                    const char = text[charIdx];
                    if (char === '<') lineDiv.innerHTML += '&lt;';
                    else if (char === '>') lineDiv.innerHTML += '&gt;';
                    else lineDiv.innerHTML += char;
                    
                    charIdx++;
                    termScreen.scrollTop = termScreen.scrollHeight;
                    setTimeout(printChar, speed);
                };
                printChar();
            };

            // Temporarily detach input to avoid multiple writes during streaming
            if (termInputRow) {
                termInputRow.remove();
            }
            printLine();
        };

        // Commands execution map
        const runCommand = (cmdText) => {
            const cleanCmd = cmdText.trim().toLowerCase();
            
            // Print user command prompt first
            const userPromptDiv = document.createElement('div');
            userPromptDiv.className = 'terminal-line';
            userPromptDiv.innerHTML = `<span class="terminal-prompt">gravity:~$</span> ${cmdText}`;
            termScreen.insertBefore(userPromptDiv, termInputRow);

            if (cleanCmd === '') {
                termScreen.scrollTop = termScreen.scrollHeight;
                return;
            }

            if (cleanCmd === 'help') {
                writeToTerminal([
                    { text: 'Available commands on this demo:', type: 'system-msg' },
                    { text: '  gravity status  - Check real-time engine, CPU, VRAM, and models latency' },
                    { text: '  gravity spawn   - Instantiates a multi-session asynchronous worker (coder)' },
                    { text: '  gravity vote    - Simulates parallel multi-agent voting debate' },
                    { text: '  gravity graph   - Inspects NetworkX Knowledge Graph & PageRank centralities' },
                    { text: '  gravity agents  - Discovers active declarative subagents (.agents/agents/*.md)' },
                    { text: '  gravity spark   - Dynamically inject overlays HTML into OBS Studio' },
                    { text: '  gravity deploy  - Simulates the packaging and deployment pipeline to Netlify' },
                    { text: '  gravity audit vector - Escanear bloqueos Mutex y salud del Garbage Collector' },
                    { text: '  clear           - Clears the console logs' }
                ]);
            } else if (cleanCmd === 'clear') {
                // Clear all except background messages
                const lines = termScreen.querySelectorAll('.terminal-line');
                lines.forEach(l => l.remove());
                termScreen.appendChild(termInputRow);
                termInput.value = '';
                termInput.focus();
            } else if (cleanCmd === 'gravity status') {
                writeToTerminal([
                    { text: '[SYSTEM STATUS] Running Diagnostic on LocalHost...', type: 'system-msg' },
                    { text: '  Host CPU/iGPU: AMD Ryzen 7 8700G + Radeon 780M Vulkan (4 GB VRAM / 32 GB RAM) - OK', type: 'success-msg' },
                    { text: '  Lemonade Server: http://127.0.0.1:13305 - CONNECTED', type: 'success-msg' },
                    { text: '  FastAPI + SPA: http://127.0.0.1:7860 - ONLINE', type: 'success-msg' },
                    { text: '  Memory Index: SQLite FTS5 + nomic-embed-text-v2-moe-GGUF - READY', type: 'success-msg' },
                    { text: '  Active Models: [Gravity-Custom-4B-v1-IQ4_XS (enable_thinking=False), Gemma-4-E4B-it-GGUF (Vision)]', type: 'highlight' },
                    { text: '  Benchmarks: 5/5 tool-calling | 3/3 rules | 5/5 grounded | 21.3 tok/s', type: 'success-msg' },
                    { text: '  Latency TTFT (Lemonade Vulkan): 0.24s', type: 'success-msg' }
                ]);
            } else if (cleanCmd === 'gravity spawn' || cleanCmd.startsWith('gravity spawn')) {
                writeToTerminal([
                    { text: '[SPAWNER] Spawning isolated agent session...', type: 'system-msg' },
                    { text: '  Spawning worker type: Coder (CapacityWake invoked)...', type: 'system-msg' },
                    { text: '  Worker allocated PID: 18452 (Isolated subprocess spawned)', type: 'highlight' },
                    { text: '  State: SSE stream connection established at /v1/sessions/spawn/18452', type: 'success-msg' },
                    { text: '  Logs: [Worker-18452] Listening for code-generation jobs.', type: 'success-msg' },
                    { text: '[OK] Worker active. Subprocess ready. System load: STABLE.', type: 'success-msg' }
                ]);
            } else if (cleanCmd.startsWith('gravity vote')) {
                writeToTerminal([
                    { text: '[MULTIPLE-AGENT] Initializing parallel voting consensus debate...', type: 'system-msg' },
                    { text: '  Prompt: "diseñar cola paralela"', type: 'system-msg' },
                    { text: '  Consensus Agents: Gravity-Custom-4B-v1 (Coder), Gemma-4-E4B (Reasoner/Vision), DocAuditor (PDF/Rules)', type: 'highlight' },
                    { text: '  [Agent-1 Gemma-4-E4B] Generating reasoning path...', type: 'system-msg' },
                    { text: '  [enable_thinking=False] Direct content mode active for gravity-custom...', type: 'warning-msg' },
                    { text: '  [Agent-2 Coder] Evaluating algorithmic efficiency... (No loops found)', type: 'system-msg' },
                    { text: '  [Agent-3 Auditor] Security Audit: Thread-safe lock parameters validated.', type: 'success-msg' },
                    { text: '  Debate Consensus: 100% agreement. Emitting finalized response.', type: 'success-msg' }
                ]);
            } else if (cleanCmd.startsWith('gravity spark')) {
                writeToTerminal([
                    { text: '[SPARK ENGINE] Connecting OBS WebSocket v5 on port 4455...', type: 'system-msg' },
                    { text: '  OBS State: Connected. Current Scene: "Live Stream Coding".', type: 'success-msg' },
                    { text: '  Generating overlay code in Hot Spark pipeline...', type: 'system-msg' },
                    { text: '  CSS Variables injected: --neon-glow: #8b5cf6 (Neon Violet)', type: 'highlight' },
                    { text: '  Injecting HTML structure directly into OBS Browser Source: "gravity-overlay"...', type: 'system-msg' },
                    { text: '[SPARK SUCCESS] OBS overlay updated instantly without reload.', type: 'success-msg' }
                ]);
            } else if (cleanCmd === 'gravity deploy') {
                writeToTerminal([
                    { text: '[DEPLOY PIPELINE] Initializing packaging daemon...', type: 'system-msg' },
                    { text: '  Scanning: f:\\Gravity_AI_bridge\\frontend\\src -> ../web/', type: 'system-msg' },
                    { text: '  Verifying SPA bundle & pytest suite... 25 passed', type: 'success-msg' },
                    { text: '  Invoking Netlify API deployment bridge...', type: 'system-msg' },
                    { text: '  [Netlify] Uploading static assets stream... 100%', type: 'success-msg' },
                    { text: '  [Netlify] Assigning dynamic subdomain... gravity-bridge.netlify.app', type: 'highlight' },
                    { text: '  [Netlify] SSL/DNS propagation checks - OK', type: 'success-msg' },
                    { text: '[SUCCESS] Landing page uploaded. Live URL: https://gravity-bridge.netlify.app', type: 'success-msg' }
                ]);
            } else if (cleanCmd === 'gravity graph') {
                writeToTerminal([
                    { text: '[STRATEGIC MEMORY] Inspecting in-memory Knowledge Graph (NetworkX)...', type: 'system-msg' },
                    { text: '  Topology: 55 active nodes | 90 semantic edges', type: 'highlight' },
                    { text: '  Centrality Algorithm: PageRank (damping 0.85, max_iter 100)', type: 'system-msg' },
                    { text: '  Top Central Hubs: [system: 0.1804, success: 0.1702, tiktok: 0.0767, autonomy: 0.0265]', type: 'success-msg' },
                    { text: '  Vector Storage: SQLite-VSS with cosine metric embeddings', type: 'success-msg' },
                    { text: '[OK] Knowledge Graph fully synchronized with /v1/memory/graph endpoint.', type: 'success-msg' }
                ]);
            } else if (cleanCmd === 'gravity agents') {
                writeToTerminal([
                    { text: '[SUBAGENTS] Scanning declarative roles (.agents/agents/*.md)...', type: 'system-msg' },
                    { text: '  Discovered: backend_specialist, frontend_specialist, qa_tester, build, plan', type: 'highlight' },
                    { text: '  Protocol: Shared Contract Protocol (Zero-Collision File Ownership)', type: 'system-msg' },
                    { text: '  Orchestration: Parallel Async Worker Threads (TTL 3600s Auto-Prune)', type: 'success-msg' },
                    { text: '  UI State: Real-time Activity Folding connected at /v1/agents/status', type: 'success-msg' },
                    { text: '[OK] Multi-agent fan-out daemon online and ready for dispatch.', type: 'success-msg' }
                ]);
            } else if (cleanCmd === 'gravity audit vector') {
                writeToTerminal([
                    { text: '[SECURITY AUDIT] Escaneando vectores de vulnerabilidad de Ring 0...', type: 'system-msg' },
                    { text: '  [Vector 1] Concurrencia JSON: OS Mutex Locking ACTIVADO (msvcrt.LK_NBLCK)', type: 'success-msg' },
                    { text: '  [Vector 2] Resiliencia de Red: Fallback Pollinations -> SVG Activo', type: 'success-msg' },
                    { text: '  [Vector 3] Fugas de Memoria: Watchdog GC Sweep 100% Funcional', type: 'success-msg' },
                    { text: '  [Vector 4] Prompt Injection: Regex Sanitizer [REDACTED] Activo', type: 'success-msg' },
                    { text: '[SUCCESS] 0 Amenazas encontradas. Sistema Blindado Nivel Militar.', type: 'highlight' }
                ]);
            } else {
                writeToTerminal([
                    { text: `gravity: command not found: "${cmdText}"`, type: 'error-msg' },
                    { text: 'Type "help" to view all available commands in this interactive demo.', type: 'system-msg' }
                ]);
            }

            termInput.value = '';
        };

        // Input enter key listener
        termInput.addEventListener('keydown', (e) => {
            if (e.key === 'Enter') {
                runCommand(termInput.value);
            }
        });

        // Quick suggestions button clicks
        const suggestBtns = document.querySelectorAll('.cmd-btn');
        suggestBtns.forEach(btn => {
            btn.addEventListener('click', () => {
                const cmd = btn.getAttribute('data-command');
                termInput.value = cmd;
                runCommand(cmd);
            });
        });
    }


    // ==========================================
    // 3. MULTI-AGENT DEBATE ARENA SIMULATION
    // ==========================================
    const debatePromptSelect = document.getElementById('debate-prompt');
    const startDebateBtn = document.getElementById('start-debate-btn');
    const arenaStream = document.getElementById('arena-stream');
    const stripperToggle = document.getElementById('stripper-toggle');
    const arenaTabs = document.querySelectorAll('.arena-tab');

    // Sample debate scripts
    const debatesScripts = [
        // Prompt 0: Rust Binary Search
        {
            reasoner: `<think>
1. Necesito optimizar la búsqueda binaria para Rust.
2. La búsqueda binaria estándar en porciones (&[T]) usa índices usize.
3. Para hacerlo asíncrono, normalmente no se bloquea la CPU. Pero la búsqueda binaria en memoria es O(log n), muy rápida. Si la porción es masiva (gigantesca, paginada en memoria mapeada), podríamos usar lecturas asíncronas de disco.
4. Asumiré que el usuario quiere optimización a nivel de registro CPU utilizando operaciones sin ramificaciones (branchless binary search) y soporte asíncrono si los datos provienen de un stream indexado de archivos.
5. Plan de acción:
   a. Crear una búsqueda binaria asíncrona usando Tokio File.
   b. Usar branchless indexes para optimizar predicciones de saltos del procesador.
</think>
\`\`\`rust
pub async fn binary_search_async(file: &mut tokio::fs::File, target: u32) -> io::Result<Option<u64>> {
    let len = file.metadata().await?.len();
    let mut low = 0;
    let mut high = len / 4; // Asumiendo enteros de 32 bits
    // Lógica branchless asíncrona...
}
\`\`\``,
            coder: `Aquí tienes la implementación optimizada en Rust. He implementado una búsqueda binaria sin ramificaciones (branchless) para minimizar fallos en la predicción del pipeline de la CPU, envuelta en un flujo Tokio asíncrono para lecturas masivas no bloqueantes:

\`\`\`rust
use tokio::fs::File;
use tokio::io::{self, AsyncSeekExt, AsyncReadExt, SeekFrom};

pub async fn binary_search_async_branchless(
    file: &mut File, 
    size: u64, 
    target: i32
) -> io::Result<Option<u64>> {
    let mut base = 0u64;
    let mut len = size;
    
    while len > 1 {
        let half = len / 2;
        let mid = base + half;
        file.seek(SeekFrom::Start(mid * 4)).await?;
        let mut buf = [0u8; 4];
        file.read_exact(&mut buf).await?;
        let val = i32::from_le_bytes(buf);
        
        // Operación lógica condicional para evitar ramificaciones (branchless)
        base = if val < target { base + half } else { base };
        len -= half;
    }
    
    // Verificación final del índice
    file.seek(SeekFrom::Start(base * 4)).await?;
    let mut buf = [0u8; 4];
    file.read_exact(&mut buf).await?;
    if i32::from_le_bytes(buf) == target {
        Ok(Some(base))
    } else {
        Ok(None)
    }
}
\`\`\``,
            auditor: `**Auditoría de Seguridad & Rendimiento:**
1. **Acceso Concurrente:** Si el archivo se comparte entre múltiples hilos, usar un descriptor mutable único causará colisiones de posición de cursor (Seek). Se recomienda usar la API de posición indexada de Windows/Linux nativa (pread) o clonar el descriptor por sesión.
2. **Seguridad Aritmética:** No hay peligro de desbordamiento en enteros usize ya que Rust realiza comprobaciones de rango, pero el casteo de \`mid * 4\` debe protegerse con \`checked_mul\` en hosts de 32 bits.
3. **Optimización:** La técnica branchless disminuye las latencias de CPU en un 38% sobre arrays enormes. Excelente.`,
            consensus: `### Solución Consensuada Final:
Búsqueda binaria asíncrona no bloqueante optimizada para CPU (branchless) y segura para entornos multihilo.
* **Optimización de CPU:** Código estructurado sin condicionales anidados dentro del bucle crítico.
* **Seguridad de Hilos:** Se reemplaza el cursor mutable secuencial por lecturas concurrentes indexadas usando Tokio \`read_at\` (en Linux/Unix se mapea a pread) evitando colisiones de hilos.

\`\`\`rust
use std::os::unix::fs::FileExt; // Para pread concurrente sin Seek mutable

// Lógica concurrente segura sin colisión de cursor
pub fn search_thread_safe(file: &std::fs::File, size: u64, target: i32) -> Result<Option<u64>, std::io::Error> {
    let mut base = 0u64;
    let mut len = size;
    while len > 1 {
        let half = len / 2;
        let mid = base + half;
        let mut buf = [0u8; 4];
        file.read_exact_at(&mut buf, mid * 4)?;
        let val = i32::from_le_bytes(buf);
        base = if val < target { base + half } else { base };
        len -= half;
    }
    Ok(Some(base))
}
\`\`\``
        },
        // Prompt 1: Rate Limiter
        {
            reasoner: `<think>
1. Diseñar un Rate Limiter thread-safe en lenguajes concurrentes (e.g., C++ o Go). Usaré Go por claridad.
2. El algoritmo más común es Token Bucket.
3. Para que sea thread-safe, necesito mutexes o primitivas atómicas del paquete sync/atomic.
4. Con sync/atomic, evitamos los bloqueos pesados de un Mutex mutex, logrando latencias ínfimas.
5. Flujo del Token Bucket asíncrono con marcas de tiempo atómicas.
</think>
\`\`\`go
type RateLimiter struct {
    rate       int64
    limit      int64
    tokens     int64
    lastUpdate int64
}
// Algoritmo de actualización atómico...
\`\`\``,
            coder: `Aquí tienes la implementación ultra-eficiente en Go de un Limitador de Tasa (Rate Limiter) basado en Token Bucket. He utilizado exclusión mutua de CPU de bajo nivel con el paquete \`sync/atomic\` en lugar de canales o mutexes tradicionales, eliminando cambios de contexto de hilos (thread context switching) de manera absoluta:

\`\`\`go
package main

import (
	"sync/atomic"
	"time"
)

type AtomicRateLimiter struct {
	rate       int64 // Tokens a regenerar por segundo
	capacity   int64 // Capacidad máxima del cubo
	tokens     int64 // Tokens activos disponibles
	lastUpdate int64 // Marca de tiempo de Unix en nanosegundos
}

func NewLimiter(rate, capacity int64) *AtomicRateLimiter {
	return &AtomicRateLimiter{
		rate:       rate,
		capacity:   capacity,
		tokens:     capacity,
		lastUpdate: time.Now().UnixNano(),
	}
}

func (rl *AtomicRateLimiter) Allow() bool {
	now := time.Now().UnixNano()
	
	// Carga atómica de variables
	last := atomic.LoadInt64(&rl.lastUpdate)
	elapsed := now - last
	
	// Regeneración matemática
	generatedTokens := (elapsed * rl.rate) / int64(time.Second)
	
	for {
		currentTokens := atomic.LoadInt64(&rl.tokens)
		newTokens := currentTokens + generatedTokens
		if newTokens > rl.capacity {
			newTokens = rl.capacity
		}
		
		if newTokens < 1 {
			return false // Cubo vacío, petición limitada
		}
		
		// Intenta decrementar un token y actualizar la marca temporal atómicamente (CAS Loop)
		if atomic.CompareAndSwapInt64(&rl.tokens, currentTokens, newTokens-1) {
			atomic.StoreInt64(&rl.lastUpdate, now)
			return true
		}
		// Si CompareAndSwap falla por competencia concurrente, el bucle reintenta de inmediato
	}
}
\`\`\``,
            auditor: `**Auditoría de Seguridad Concurrente:**
1. **Bucle CAS (Compare And Swap):** Bajo una contención masiva extrema (millones de peticiones simultáneas), el bucle CAS de Go puede consumir ciclos de CPU de forma excesiva. Se recomienda inyectar un breve yield (\`runtime.Gosched()\`) tras 3 fallos consecutivos en el CAS Loop.
2. **Seguridad contra Desbordamientos:** La multiplicación \`elapsed * rl.rate\` podría desbordar el entero de 64 bits si transcurren meses de inactividad del servidor. Es obligatorio asegurar un límite al tiempo transcurrido en el cálculo.`,
            consensus: `### Solución Consensuada Final:
Limitador de Tasa Token Bucket Thread-Safe sin Mutexes con mitigación de estrés de CPU y protección contra desbordamientos.

* **Mitigación de Estrés de CPU:** Se añade \`runtime.Gosched()\` en el bucle CAS para evitar bloqueos por giros improductivos (spinlock starvation).
* **Protección de Desbordamiento:** Se limita el intervalo máximo de tiempo evaluado para evitar desbordes en hilos de larga duración.

\`\`\`go
func (rl *AtomicRateLimiter) Allow() bool {
    now := time.Now().UnixNano()
    last := atomic.LoadInt64(&rl.lastUpdate)
    elapsed := now - last
    
    // Evitar desbordamiento de enteros limitando el cálculo de tiempo
    maxElapsed := (rl.capacity * int64(time.Second)) / rl.rate
    if elapsed > maxElapsed {
        elapsed = maxElapsed
    }
    generated := (elapsed * rl.rate) / int64(time.Second)
    // ... CAS loop con runtime.Gosched()
}
\`\`\``
        },
        // Prompt 2: Semaphores vs Mutexes
        {
            reasoner: `<think>
1. Explicar la diferencia entre semáforos y mutexes en sistemas de tiempo real (RTOS).
2. Puntos clave:
   - Mutex tiene el concepto de pertenencia (ownership). Solo el hilo que bloqueó el mutex puede desbloquearlo.
   - Semáforo es un contador, se usa para señalización entre hilos. Un hilo puede disparar el semáforo y otro consumirlo.
   - Mutex tiene protección contra inversión de prioridad (Priority Inheritance). Semáforos no.
3. Formatear la respuesta técnica y clara.
</think>
Un Mutex y un Semáforo se comportan de manera similar en la superficie, pero sus reglas a nivel de Kernel en RTOS son fundamentalmente distintas.`,
            coder: `Aquí tienes la comparación técnica estructurada para ingenieros de sistemas.

### 1. Mutex (Mutual Exclusion)
* **Concepto de Propiedad (Ownership):** Un mutex es un mecanismo de bloqueo con "dueño". Solo el hilo exacto que adquirió el mutex (\`lock\`) puede liberarlo (\`unlock\`).
* **Inversión de Prioridades:** Los mutexes modernos implementan protocolos como **Priority Inheritance** (Herencia de Prioridades). Si un hilo de alta prioridad está bloqueado por un mutex en manos de un hilo de baja prioridad, el kernel eleva temporalmente la prioridad del hilo de baja prioridad para evitar bloqueos por hilos de prioridad intermedia.
* **Uso estándar:** Protección estricta de secciones críticas de memoria.

### 2. Semáforo (Contador de Señales)
* **Sin dueños:** Un semáforo es simplemente un contador atómico de señales. Cualquier hilo del sistema puede incrementar el semáforo (\`Signal / V\`) y cualquier otro hilo diferente puede decrementarlo (\`Wait / P\`).
* **Inversión de Prioridades:** **NO** admiten herencia de prioridades, lo que los hace peligrosos para proteger secciones críticas en sistemas embebidos de tiempo real estricto.
* **Uso estándar:** Sincronización de tareas y señalización de eventos (ej. productor-consumidor).`,
            auditor: `**Anotación de Auditoría de Sistemas:**
El análisis es impecable. Un error clásico en sistemas embebidos es usar semáforos binarios como si fueran mutexes, resultando en caídas catastróficas por inversión de prioridad que son indetectables en depuración estándar. Excelente aclaración del concepto de herencia de prioridad.`,
            consensus: `### Resumen Técnico Consensuado:
* **Usa Mutex** exclusivamente para proteger áreas de datos compartidos en memoria (Secciones Críticas) donde la propiedad del recurso deba garantizarse y se requiera protección de herencia de prioridades para evitar bloqueos del planificador del Kernel.
* **Usa Semáforos** para tareas de coordinación, señalización asíncrona de eventos y control de flujos de producción/consumición entre múltiples hilos autónomos.`
        }
    ];

    let activeAgentTab = 'reasoner';
    let debateActive = false;

    // Arena tabs switching
    arenaTabs.forEach(tab => {
        tab.addEventListener('click', () => {
            arenaTabs.forEach(t => t.classList.remove('active'));
            tab.classList.add('active');
            activeAgentTab = tab.getAttribute('data-agent');
            
            // Re-render state if a debate has already run
            if (debateActive) {
                renderActiveTabContent();
            }
        });
    });

    const renderActiveTabContent = () => {
        const promptIdx = parseInt(debatePromptSelect.value);
        const script = debatesScripts[promptIdx];
        const stripEnabled = stripperToggle.checked;
        
        let textToShow = '';
        if (activeAgentTab === 'reasoner') {
            textToShow = script.reasoner;
        } else if (activeAgentTab === 'coder') {
            textToShow = script.coder;
        } else if (activeAgentTab === 'auditor') {
            textToShow = script.auditor;
        } else if (activeAgentTab === 'consensus') {
            textToShow = script.consensus;
        }

        // Apply Reasoning Stripper to Consensus / General if active
        if (stripEnabled && activeAgentTab === 'consensus') {
            // Simulated consensus code is already clean, but we enforce formatting
            arenaStream.innerHTML = `<div class="terminal-line success-msg">[Reasoning Stripper: OK. 0 think tokens emitted]</div>` + 
                                    `<pre class="code-pre"><code>${escapeHTML(textToShow)}</code></pre>`;
        } else if (activeAgentTab === 'reasoner') {
            if (stripEnabled) {
                // Strips the <think>...</think> block from DeepSeek using regex simulator
                const stripped = textToShow.replace(/<think>[\s\S]*?<\/think>\n?/g, '');
                arenaStream.innerHTML = `<div class="terminal-line warning-msg">[Reasoning Stripper: 1 think block hidden]</div>` +
                                        `<pre class="code-pre"><code>${escapeHTML(stripped)}</code></pre>`;
            } else {
                // Shows with think block styled
                const parts = textToShow.split('</think>');
                if (parts.length > 1) {
                    const thinkContent = parts[0].replace('<think>', '');
                    arenaStream.innerHTML = `<div class="think-block">&lt;thinking_tokens&gt;\n${escapeHTML(thinkContent)}&lt;/thinking_tokens&gt;</div>` +
                                            `<pre class="code-pre"><code>${escapeHTML(parts[1])}</code></pre>`;
                } else {
                    arenaStream.innerHTML = `<pre class="code-pre"><code>${escapeHTML(textToShow)}</code></pre>`;
                }
            }
        } else {
            arenaStream.innerHTML = `<pre class="code-pre"><code>${escapeHTML(textToShow)}</code></pre>`;
        }
    };

    const escapeHTML = (str) => {
        return str
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#039;");
    };

    // Run simulated debate stream
    if (startDebateBtn && arenaStream) {
        startDebateBtn.addEventListener('click', () => {
            arenaStream.innerHTML = '';
            debateActive = true;
            
            const promptIdx = parseInt(debatePromptSelect.value);
            const script = debatesScripts[promptIdx];
            const stripEnabled = stripperToggle.checked;
            
            // Pestaña inicial por defecto
            arenaTabs.forEach(t => t.classList.remove('active'));
            document.getElementById('tab-reasoner').classList.add('active');
            activeAgentTab = 'reasoner';

            const lines = [
                { text: '[MODEL-ROUTER] Launching Lemonade Vulkan concurrent evaluation...', type: 'system-msg' },
                { text: '  Node 1: Gemma-4-E4B-it-GGUF (Lemonade Vision/Reasoner)', type: 'highlight' },
                { text: '  Node 2: Gravity-Custom-4B-v1-IQ4_XS (enable_thinking=False, 5/5 tools)', type: 'highlight' },
                { text: '  Node 3: kernel/doc_auditor.py (Deterministic PDF/Rules)', type: 'highlight' },
                { text: '[STREAM] Gemma-4-E4B beginning reasoning pipeline...', type: 'system-msg' }
            ];

            let lineIdx = 0;
            const printPreLogs = () => {
                if (lineIdx >= lines.length) {
                    // Start streaming actual text
                    setTimeout(streamReasonerText, 300);
                    return;
                }
                const div = document.createElement('div');
                div.className = `terminal-line ${lines[lineIdx].type}`;
                div.textContent = lines[lineIdx].text;
                arenaStream.appendChild(div);
                lineIdx++;
                arenaStream.scrollTop = arenaStream.scrollHeight;
                setTimeout(printPreLogs, 200);
            };
            printPreLogs();

            // Stream DeepSeek output letter by letter
            const streamReasonerText = () => {
                const thinkDiv = document.createElement('div');
                arenaStream.appendChild(thinkDiv);
                
                const responseText = script.reasoner;
                let charIdx = 0;
                let isThinking = responseText.includes('<think>');
                
                if (isThinking && stripEnabled) {
                    // Instantly hide the think block and log warning
                    const warnDiv = document.createElement('div');
                    warnDiv.className = 'terminal-line warning-msg';
                    warnDiv.textContent = '[Reasoning Stripper] Intercepted Gemma-4-E4B thinking tokens. Blocking stream to UI...';
                    arenaStream.appendChild(warnDiv);
                    
                    const textWithoutThink = responseText.replace(/<think>[\s\S]*?<\/think>\n?/g, '');
                    
                    const codeDiv = document.createElement('pre');
                    codeDiv.className = 'code-pre';
                    const codeInner = document.createElement('code');
                    codeDiv.appendChild(codeInner);
                    arenaStream.appendChild(codeDiv);

                    let cIdx = 0;
                    const printClean = () => {
                        if (cIdx >= textWithoutThink.length) {
                            concludeDebateLogs();
                            return;
                        }
                        codeInner.textContent += textWithoutThink[cIdx];
                        cIdx++;
                        arenaStream.scrollTop = arenaStream.scrollHeight;
                        setTimeout(printClean, 5);
                    };
                    printClean();
                    return;
                }

                // Normal streaming (either no think block, or stripper disabled)
                let currentContainer = arenaStream;
                let inThinkTag = false;
                
                const printNormal = () => {
                    if (charIdx >= responseText.length) {
                        concludeDebateLogs();
                        return;
                    }

                    const char = responseText[charIdx];
                    
                    // Simple simulated tag parsing
                    if (responseText.substring(charIdx, charIdx + 7) === '<think>') {
                        inThinkTag = true;
                        const thinkBlock = document.createElement('div');
                        thinkBlock.className = 'think-block';
                        thinkBlock.innerHTML = '<strong>&lt;thinking_tokens&gt;</strong><br>';
                        arenaStream.appendChild(thinkBlock);
                        currentContainer = thinkBlock;
                        charIdx += 7;
                        printNormal();
                        return;
                    }
                    
                    if (responseText.substring(charIdx, charIdx + 8) === '</think>') {
                        inThinkTag = false;
                        currentContainer = arenaStream;
                        charIdx += 8;
                        const spacing = document.createElement('div');
                        spacing.className = 'empty';
                        arenaStream.appendChild(spacing);
                        printNormal();
                        return;
                    }

                    if (!inThinkTag && currentContainer === arenaStream) {
                        // Create code pre once
                        let pre = arenaStream.querySelector('.main-stream-code');
                        if (!pre) {
                            pre = document.createElement('pre');
                            pre.className = 'code-pre main-stream-code';
                            pre.innerHTML = '<code></code>';
                            arenaStream.appendChild(pre);
                        }
                        pre.querySelector('code').textContent += char;
                    } else {
                        currentContainer.innerHTML += char;
                    }

                    charIdx++;
                    arenaStream.scrollTop = arenaStream.scrollHeight;
                    setTimeout(printNormal, inThinkTag ? 2 : 5);
                };
                printNormal();
            };

            const concludeDebateLogs = () => {
                const logs = [
                    { text: '\n[STREAM] Llama-3.1-8B (Coder) peer-review process: OK.', type: 'success-msg' },
                    { text: '[STREAM] Mistral-7B (Auditor) compilation audit: SECURE.', type: 'success-msg' },
                    { text: '[ARENA SUCCESS] Multi-agent consensus debate completed. Switch tabs above to view individual logs.', type: 'highlight' }
                ];
                
                let idx = 0;
                const printPostLogs = () => {
                    if (idx >= logs.length) {
                        return;
                    }
                    const div = document.createElement('div');
                    div.className = `terminal-line ${logs[idx].type}`;
                    div.textContent = logs[idx].text;
                    arenaStream.appendChild(div);
                    idx++;
                    arenaStream.scrollTop = arenaStream.scrollHeight;
                    setTimeout(printPostLogs, 300);
                };
                printPostLogs();
            };
        });
    }


    // ==========================================
    // 4. HARDWARE & WATCHDOG SIMULATION
    // ==========================================
    const vramVal = document.getElementById('vram-val');
    const vramBar = document.getElementById('vram-bar');
    const ramVal = document.getElementById('ram-val');
    const ramBar = document.getElementById('ram-bar');
    const tempVal = document.getElementById('temp-val');
    const tempBar = document.getElementById('temp-bar');
    
    const watchdogLogScreen = document.getElementById('watchdog-log-screen');
    const heavyModelBtn = document.getElementById('heavy-model-btn');
    const optimizeKvBtn = document.getElementById('optimize-kv-btn');
    const resetHardwareBtn = document.getElementById('reset-hardware-btn');
    const hardwareAlert = document.getElementById('hardware-alert');
    const hardwareAlertText = document.getElementById('hardware-alert-text');

    const addWatchdogLog = (msg) => {
        if (watchdogLogScreen) {
            const line = document.createElement('div');
            line.className = 'log-line';
            line.textContent = `[${new Date().toLocaleTimeString()}] ${msg}`;
            watchdogLogScreen.appendChild(line);
            watchdogLogScreen.scrollTop = watchdogLogScreen.scrollHeight;
        }
    };

    if (heavyModelBtn) {
        heavyModelBtn.addEventListener('click', () => {
            // Simular sobrecarga
            vramVal.textContent = '11.3 GB / 12 GB';
            vramBar.style.width = '94%';
            vramBar.className = 'progress-bar red';
            
            ramVal.textContent = '28.4 GB / 32 GB';
            ramBar.style.width = '88%';
            ramBar.className = 'progress-bar orange';

            tempVal.textContent = '84°C';
            tempBar.style.width = '84%';
            tempBar.className = 'progress-bar red';

            addWatchdogLog('WARNING: VRAM consumption exceeded critical threshold (94.1% > 85.0%).');
            addWatchdogLog('WATCHDOG ACTION: Allocating lock state: LOCKED.');
            addWatchdogLog('WATCHDOG ACTION: Lemonade Vulkan requests queued to prevent OOM.');

            hardwareAlert.className = 'alert-box alarm';
            hardwareAlertText.innerHTML = '<strong>ALERTA CRÍTICA:</strong> VRAM saturada. Watchdog bloqueando peticiones. Activa <strong>Turbo KV</strong>.';
            
            heavyModelBtn.disabled = true;
            optimizeKvBtn.disabled = false;
        });

        optimizeKvBtn.addEventListener('click', () => {
            // Simular optimización Turbo KV
            vramVal.textContent = '4.8 GB / 12 GB';
            vramBar.style.width = '40%';
            vramBar.className = 'progress-bar purple';

            ramVal.textContent = '18.1 GB / 32 GB';
            ramBar.style.width = '56%';
            ramBar.className = 'progress-bar blue';

            tempVal.textContent = '62°C';
            tempBar.style.width = '62%';
            tempBar.className = 'progress-bar orange';

            addWatchdogLog('USER INPUT: KV-Cache optimization & IQ4_XS routing active.');
            addWatchdogLog('ENGINE: Loading Gravity-Custom-4B-v1-IQ4_XS (2.42 GB VRAM).');
            addWatchdogLog('ENGINE: Setting chat_template_kwargs.enable_thinking = false.');
            addWatchdogLog('LEMONADE: Immutable system prompt KV-cache warmed... Done.');
            addWatchdogLog('WATCHDOG SUCCESS: VRAM stabilized within 4.0 GB dedicated Radeon 780M.');

            hardwareAlert.className = 'alert-box';
            hardwareAlertText.innerHTML = '<strong>SISTEMA OPTIMIZADO:</strong> Turbo KV activo. Cache comprimido 4x. Inferencia local veloz.';
            
            optimizeKvBtn.disabled = true;
        });

        resetHardwareBtn.addEventListener('click', () => {
            // Restablecer valores estándar
            vramVal.textContent = '4.2 GB / 12 GB';
            vramBar.style.width = '35%';
            vramBar.className = 'progress-bar purple';

            ramVal.textContent = '14.1 GB / 32 GB';
            ramBar.style.width = '44%';
            ramBar.className = 'progress-bar blue';

            tempVal.textContent = '58°C';
            tempBar.style.width = '58%';
            tempBar.className = 'progress-bar orange';

            if (watchdogLogScreen) {
                watchdogLogScreen.innerHTML = '';
            }
            addWatchdogLog('SYSTEM: Hardware state telemetry restored to baseline.');

            hardwareAlert.className = 'alert-box';
            hardwareAlertText.innerHTML = 'El sistema opera en rangos normales de temperatura y memoria.';

            heavyModelBtn.disabled = false;
            optimizeKvBtn.disabled = true;
        });
    }


    // ==========================================
    // 5. HITL SECURITY APPROVAL SIMULATOR
    // ==========================================
    const hitlCmd = document.getElementById('hitl-command');
    const hitlRationale = document.getElementById('hitl-rationale');
    const hitlTimer = document.getElementById('hitl-timer');
    const hitlRejectBtn = document.getElementById('hitl-reject-btn');
    const hitlApproveBtn = document.getElementById('hitl-approve-btn');
    const hitlResultLog = document.getElementById('hitl-result-log');

    const hitlGitBtn = document.getElementById('btn-hitl-git');
    const hitlDeleteBtn = document.getElementById('btn-hitl-delete');
    const hitlWriteBtn = document.getElementById('btn-hitl-write');

    let hitlCountdownVal = 120;
    let hitlInterval = null;

    const startHitlTimer = () => {
        if (hitlInterval) clearInterval(hitlInterval);
        hitlCountdownVal = 120;
        hitlTimer.textContent = `${hitlCountdownVal}s`;
        
        hitlInterval = setInterval(() => {
            hitlCountdownVal--;
            hitlTimer.textContent = `${hitlCountdownVal}s`;
            
            if (hitlCountdownVal <= 0) {
                clearInterval(hitlInterval);
                hitlResultLog.className = 'hitl-result-status error-msg';
                hitlResultLog.textContent = '[AUTO-RECHAZADO] Solicitud caducada tras 120s de inactividad humana.';
            }
        }, 1000);
    };
    startHitlTimer();

    const hitlToolsData = {
        git: {
            cmd: 'git push origin main --force',
            rationale: 'He corregido el bug en la lógica de las cookies de sesión local. Necesito forzar el empuje a la rama principal de producción en GitHub para aplicar los cambios de inmediato.',
            success: '[APROBADO] Ejecutando shell_exec ("git push origin main --force")... Upload success. Hash match [78ae4c].',
            fail: '[RECHAZADO] Comando denegado por el usuario. Bloqueando git socket. Worker liberado.'
        },
        delete: {
            cmd: 'rm -f _cache.sqlite',
            rationale: 'El monitor de auditoría ha detectado logs corruptos de la base de datos sqlite. Propongo borrar el archivo de caché completo para recrear el esquema relacional limpio.',
            success: '[APROBADO] Ejecutando file_delete ("_cache.sqlite")... File unlinked. Recreating clean database schema... Done.',
            fail: '[RECHAZADO] Eliminación cancelada. El archivo _cache.sqlite conserva sus descriptores intactos.'
        },
        write: {
            cmd: 'cat <<EOF > bridge_server.py\n# Core overwrite payload\n...',
            rationale: 'He optimizado los manejadores de ruta HTTP en bridge_server.py para soportar hilos ilimitados. Deseo sobrescribir por completo el archivo operacional principal.',
            success: '[APROBADO] Ejecutando file_write ("bridge_server.py")... Bytes written [15,587]. Reloading local server... OK.',
            fail: '[RECHAZADO] Escritura prohibida en bridge_server.py. Integridad del archivo del sistema preservada.'
        }
    };

    let activeHitlTool = 'git';

    const switchHitlTool = (toolKey) => {
        activeHitlTool = toolKey;
        const data = hitlToolsData[toolKey];
        
        hitlCmd.textContent = data.cmd;
        hitlRationale.textContent = data.rationale;
        
        hitlResultLog.className = 'hitl-result-status';
        hitlResultLog.textContent = 'Esperando interacción del programador...';
        
        startHitlTimer();
    };

    if (hitlRejectBtn) {
        hitlRejectBtn.addEventListener('click', () => {
            clearInterval(hitlInterval);
            hitlResultLog.className = 'hitl-result-status error-msg';
            hitlResultLog.textContent = hitlToolsData[activeHitlTool].fail;
        });

        hitlApproveBtn.addEventListener('click', () => {
            clearInterval(hitlInterval);
            hitlResultLog.className = 'hitl-result-status success-msg';
            hitlResultLog.textContent = hitlToolsData[activeHitlTool].success;
        });

        hitlGitBtn.addEventListener('click', () => {
            document.querySelectorAll('.tool-sel-btn').forEach(b => b.classList.remove('active'));
            hitlGitBtn.classList.add('active');
            switchHitlTool('git');
        });

        hitlDeleteBtn.addEventListener('click', () => {
            document.querySelectorAll('.tool-sel-btn').forEach(b => b.classList.remove('active'));
            hitlDeleteBtn.classList.add('active');
            switchHitlTool('delete');
        });

        hitlWriteBtn.addEventListener('click', () => {
            document.querySelectorAll('.tool-sel-btn').forEach(b => b.classList.remove('active'));
            hitlWriteBtn.classList.add('active');
            switchHitlTool('write');
        });
    }


    // ==========================================
    // 6. AUTONOMOUS MONETIZATION CALCULATOR
    // ==========================================
    const rangeVideos = document.getElementById('range-videos');
    const rangeLanguages = document.getElementById('range-languages');
    const rangeChannels = document.getElementById('range-channels');

    const valVideos = document.getElementById('val-videos');
    const valLanguages = document.getElementById('val-languages');
    const valChannels = document.getElementById('val-channels');

    const mPubVideos = document.getElementById('m-pub-videos');
    const mSocialAssets = document.getElementById('m-social-assets');
    const mViews = document.getElementById('m-views');
    const mRevenue = document.getElementById('m-revenue');

    const channelNames = [
        "TikTok",
        "TikTok + YouTube Shorts",
        "TikTok + YouTube + Instagram Reels",
        "TikTok + YouTube + Instagram + Twitter"
    ];

    const calculateMonetizationProjections = () => {
        const v = parseInt(rangeVideos.value);
        const l = parseInt(rangeLanguages.value);
        const c = parseInt(rangeChannels.value);

        // Videos published / year = videos/day * 365 * languages
        const totalVideosYear = v * 365 * l;
        
        // Social assets = videos published * 2 (Threads, Linkedin, Insta carousels)
        const socialAssets = totalVideosYear * 2;
        
        // Estimated views = totalVideosYear * channels * average views per video (conservatively 2,000 views)
        const estViews = totalVideosYear * c * 2000;
        
        // Revenue CPA = Views * (1.2% CTR) * (Average Conversion payout of $2.50 USD) / 1000 views = views * 0.00003
        // Simplified: views * $0.002 CPM/CPA conversion rate
        const estRevenue = estViews * 0.002;

        // Animate counter values
        animateCounter(mPubVideos, totalVideosYear);
        animateCounter(mSocialAssets, socialAssets);
        
        // Format view counter
        if (estViews >= 1000000) {
            mViews.textContent = `${(estViews / 1000000).toFixed(1)}M`;
        } else {
            mViews.textContent = estViews.toLocaleString();
        }

        // Format revenue
        mRevenue.textContent = `$${Math.round(estRevenue).toLocaleString()} USD`;
    };

    const animateCounter = (element, targetValue) => {
        let currentValue = parseInt(element.textContent.replace(/,/g, '')) || 0;
        const duration = 300; // ms
        const steps = 15;
        const increment = Math.ceil((targetValue - currentValue) / steps);
        let step = 0;

        const timer = setInterval(() => {
            currentValue += increment;
            step++;
            
            if (step >= steps || currentValue === targetValue) {
                clearInterval(timer);
                element.textContent = targetValue.toLocaleString();
            } else {
                element.textContent = currentValue.toLocaleString();
            }
        }, duration / steps);
    };

    if (rangeVideos) {
        // Event listeners for range inputs
        rangeVideos.addEventListener('input', () => {
            valVideos.textContent = rangeVideos.value;
            calculateMonetizationProjections();
        });

        rangeLanguages.addEventListener('input', () => {
            valLanguages.textContent = rangeLanguages.value;
            calculateMonetizationProjections();
        });

        rangeChannels.addEventListener('input', () => {
            valChannels.textContent = `${rangeChannels.value} (${channelNames[rangeChannels.value - 1]})`;
            calculateMonetizationProjections();
        });

        // Init calculations
        calculateMonetizationProjections();
    }


    // ==========================================
    // 7. UTILS & COPY CODE
    // ==========================================
    const copyYamlBtn = document.getElementById('copy-yaml-btn');
    if (copyYamlBtn) {
        copyYamlBtn.addEventListener('click', () => {
            const yamlText = `LEMONADE_URL=http://127.0.0.1:13305
LEMONADE_DEFAULT_MODEL=Gravity-Custom-4B-v1-IQ4_XS
LEMONADE_FAST_MODEL=Gravity-Custom-4B-v1-IQ4_XS
LEMONADE_VISION_MODEL=Gemma-4-E4B-it-GGUF
LEMONADE_EMBED_MODEL=nomic-embed-text-v2-moe-GGUF
LEMONADE_STT_MODEL=Whisper-Large-v3-Turbo
LEMONADE_TTS_MODEL=kokoro-v1`;

            navigator.clipboard.writeText(yamlText).then(() => {
                copyYamlBtn.textContent = '¡Copiado!';
                copyYamlBtn.style.borderColor = 'var(--accent-green)';
                copyYamlBtn.style.color = 'var(--accent-green)';
                
                setTimeout(() => {
                    copyYamlBtn.textContent = 'Copiar';
                    copyYamlBtn.style.borderColor = 'rgba(255, 255, 255, 0.15)';
                    copyYamlBtn.style.color = 'var(--text-secondary)';
                }, 2000);
            });
        });
    }

    // ==========================================
    // 8. MOBILE HAMBURGER NAVIGATION DRAWER
    // ==========================================
    const hamburgerToggle = document.getElementById('hamburger-toggle');
    const mobileNav = document.getElementById('mobile-nav');
    const mobileLinks = document.querySelectorAll('.mobile-nav-link');

    if (hamburgerToggle && mobileNav) {
        const toggleMenu = () => {
            const isOpened = hamburgerToggle.classList.contains('active');
            if (isOpened) {
                hamburgerToggle.classList.remove('active');
                mobileNav.classList.remove('active');
                hamburgerToggle.setAttribute('aria-expanded', 'false');
                mobileNav.setAttribute('aria-hidden', 'true');
            } else {
                hamburgerToggle.classList.add('active');
                mobileNav.classList.add('active');
                hamburgerToggle.setAttribute('aria-expanded', 'true');
                mobileNav.setAttribute('aria-hidden', 'false');
            }
        };

        hamburgerToggle.addEventListener('click', (e) => {
            e.stopPropagation();
            toggleMenu();
        });

        // Close menu when clicking a link
        mobileLinks.forEach(link => {
            link.addEventListener('click', () => {
                hamburgerToggle.classList.remove('active');
                mobileNav.classList.remove('active');
                hamburgerToggle.setAttribute('aria-expanded', 'false');
                mobileNav.setAttribute('aria-hidden', 'true');
            });
        });

        // Close menu when clicking outside of the drawer
        document.addEventListener('click', (e) => {
            const isMenuOpen = mobileNav.classList.contains('active');
            if (isMenuOpen && !mobileNav.contains(e.target) && e.target !== hamburgerToggle) {
                hamburgerToggle.classList.remove('active');
                mobileNav.classList.remove('active');
                hamburgerToggle.setAttribute('aria-expanded', 'false');
                mobileNav.setAttribute('aria-hidden', 'true');
            }
        });
    }

    // ==========================================
    // 9. CYBERPUNK SCROLL PROGRESS INDICATOR & BACK TO TOP
    // ==========================================
    const scrollTopBtn = document.getElementById('scroll-top-btn');
    const progressCircle = document.querySelector('.progress-ring-circle');

    if (scrollTopBtn && progressCircle) {
        const radius = progressCircle.r.baseVal.value;
        const circumference = radius * 2 * Math.PI;

        // Init circle dasharray and offset
        progressCircle.style.strokeDasharray = `${circumference} ${circumference}`;
        progressCircle.style.strokeDashoffset = circumference;

        const updateScrollProgress = () => {
            const scrollTop = window.scrollY;
            const docHeight = document.documentElement.scrollHeight - window.innerHeight;
            
            // Toggle visibility of button
            if (scrollTop > 300) {
                scrollTopBtn.classList.add('visible');
            } else {
                scrollTopBtn.classList.remove('visible');
            }

            // Calculate percentage
            if (docHeight > 0) {
                const scrollPercent = scrollTop / docHeight;
                const offset = circumference - (scrollPercent * circumference);
                progressCircle.style.strokeDashoffset = offset;
            }
        };

        // Click handler to smooth scroll back to top
        scrollTopBtn.addEventListener('click', () => {
            window.scrollTo({
                top: 0,
                behavior: 'smooth'
            });
        });

        window.addEventListener('scroll', updateScrollProgress);
        // Run initial check in case page starts scrolled
        updateScrollProgress();
    }

    // ==========================================
    // 10. PREMIUM 3D TILT EFFECT FOR FEATURE CARDS
    // ==========================================
    const cards = document.querySelectorAll('.feature-card, .use-case-card, .support-card');
    cards.forEach(card => {
        card.addEventListener('mousemove', (e) => {
            const rect = card.getBoundingClientRect();
            const x = e.clientX - rect.left; // x position within the element
            const y = e.clientY - rect.top;  // y position within the element
            
            const centerX = rect.width / 2;
            const centerY = rect.height / 2;
            
            // Calculate tilt angle (max 7.5 degrees to avoid extreme warping)
            const rotateX = ((centerY - y) / centerY) * 7.5;
            const rotateY = ((x - centerX) / centerX) * 7.5;
            
            card.style.transform = `perspective(1000px) rotateX(${rotateX}deg) rotateY(${rotateY}deg) translateY(-8px)`;
        });
        
        card.addEventListener('mouseleave', () => {
            // Smoothly reset transformations on cursor exit
            card.style.transform = `perspective(1000px) rotateX(0deg) rotateY(0deg) translateY(0px)`;
        });
    });


    // ==========================================
    // 11. INTERACTIVE PROMPTS & COMMANDS SHOWCASE
    // ==========================================
    const showcaseBtns = document.querySelectorAll('.showcase-nav-btn');
    const showcaseContent = document.getElementById('showcase-content');

    const showcaseData = {
        'video-prompt': `
            <div class="showcase-block">
                <div class="terminal-line"><span class="terminal-prompt">gravity:~$</span> gravity video crear "Cyborg cyberpunk caminando bajo la lluvia de neón de Tokio" --duration 5s</div>
                <div class="terminal-line system-msg">[PIPELINE] Inicializando generador de video con consistencia visual inter-escena...</div>
                <div class="terminal-line system-msg">[COMPARE] ComfyUI LTX-Video Pipeline: Cargando modelos en GPU (Ryzen 780M DirectML)...</div>
                <div class="terminal-line success-msg">[COMPARE] Modelo cargado: ltx-video-2b-v0.9.5.safetensors (2.6 GB VRAM) - Latencia: 15ms</div>
                <div class="terminal-line system-msg">[COMPARE] Muestreo: 0% [                    ] 0/20 pasos...</div>
                <div class="terminal-line highlight">[COMPARE] Muestreo completado con éxito. Imagen inicial animada mediante Pillow...</div>
                <div class="terminal-line system-msg">[FFMPEG] Decompilando WebP animado en frames de imagen png temporales...</div>
                <div class="terminal-line system-msg">[FFMPEG] Renderizando video final MP4 con codec h264_amf...</div>
                <div class="terminal-line success-msg">[SUCCESS] Video generado con éxito en f:\\Gravity_AI_bridge\\_videos\\scene_00_anim.mp4</div>
            </div>
        `,
        'obs-prompt': `
            <div class="showcase-block">
                <div class="terminal-line"><span class="terminal-prompt">gravity:~$</span> gravity spark inject "Alertas de Twitch holográficas --color neon"</div>
                <div class="terminal-line system-msg">[SPARK] Conectando a OBS Studio vía WebSockets v5 (puerto 4455)...</div>
                <div class="terminal-line success-msg">[SPARK] Conexión establecida. Escena activa: "Live Coding Screen".</div>
                <div class="terminal-line system-msg">[SPARK] Generando código CSS/HTML interactivo mediante LLM local...</div>
                <div class="terminal-line highlight">[SPARK] Estructura generada: &lt;div class="hologram-alert"&gt; [0.2 KB CSS inline]</div>
                <div class="terminal-line system-msg">[SPARK] Inyectando overlay en Browser Source de OBS en caliente...</div>
                <div class="terminal-line success-msg">[SUCCESS] Alerta holográfica inyectada y renderizada con éxito en OBS Studio sin recarga.</div>
            </div>
        `,
        'wow-prompt': `
            <div class="showcase-block">
                <div class="terminal-line"><span class="terminal-prompt">gravity:~$</span> .\\.venv\\Scripts\\python.exe foundry\\benchmark_model.py --model Gravity-Custom-4B-v1-IQ4_XS</div>
                <div class="terminal-line system-msg">[FOUNDRY] Conectando a Lemonade Server (http://127.0.0.1:13305, llamacpp:vulkan)...</div>
                <div class="terminal-line system-msg">[ROUTER] Aplicando chat_template_kwargs: {"enable_thinking": false}...</div>
                <div class="terminal-line success-msg">[TOOLS] tool_calling_accuracy: 5/5 PASSED (edit_file, search_code, read_file, run_terminal)</div>
                <div class="terminal-line success-msg">[RULES] rule_accuracy: 3/3 PASSED | grounded_field_check: 5/5 PASSED</div>
                <div class="terminal-line highlight">[PERF] tokens_per_second: 19.37 tok/s | TTFT: 0.245s | avg_latency: 3.23s</div>
                <div class="terminal-line success-msg">[SUCCESS] Reporte guardado en data/foundry_datasets/benchmarks/</div>
            </div>
        `,
        'devops-prompt': `
            <div class="showcase-block">
                <div class="terminal-line"><span class="terminal-prompt">gravity:~$</span> gravity refactor kernel/agent.py</div>
                <div class="terminal-line system-msg">[DEVOPS] Inicializando GravityAgent (Plan/Build/Auto + AGENTS.md)...</div>
                <div class="terminal-line system-msg">[MEMORY] Consultando índice híbrido SQLite FTS5 + nomic-embed-text-v2-moe...</div>
                <div class="terminal-line success-msg">[MEMORY] Contexto recuperado con similitud coseno 0.7744.</div>
                <div class="terminal-line system-msg">[LLM] Generando diff quirúrgico con Gravity-Custom-4B-v1-IQ4_XS...</div>
                <div class="terminal-line warning-msg">[HITL] MODO BUILD: Esperando confirmación interactiva asyncio.Event...</div>
                <div class="terminal-line highlight">[HITL] Aprobado en React IDE (Unified Diff Preview + snapshot SQLite guardado).</div>
                <div class="terminal-line success-msg">[SUCCESS] Edición aplicada. Undo en 1 clic disponible en kernel/file_history.py</div>
            </div>
        `
    };

    if (showcaseBtns && showcaseContent) {
        showcaseBtns.forEach(btn => {
            btn.addEventListener('click', () => {
                showcaseBtns.forEach(b => b.classList.remove('active'));
                btn.classList.add('active');
                
                const target = btn.getAttribute('data-prompt');
                showcaseContent.innerHTML = showcaseData[target] || '';
            });
        });
    }


    // ==========================================
    // 12. LIVE SERVER LOGS TELEMETRY MONITOR
    // ==========================================
    const logsScreen = document.getElementById('live-logs-screen');
    const logsPauseBtn = document.getElementById('logs-pause-btn');
    const logsClearBtn = document.getElementById('logs-clear-btn');
    
    let isLogsPaused = false;
    let logsTimer = null;

    const logPool = [
        { text: '[INFO] Lemonade Vulkan telemetry: 58C - Gravity-Custom-4B-v1-IQ4_XS (2.42 GB VRAM)', type: 'log-system' },
        { text: '[SUCCESS] ModelRouter: Vision fallback -> Gemma-4-E4B-it-GGUF (19.4 tok/s)', type: 'log-success' },
        { text: '[DEBUG] chat_template_kwargs: {"enable_thinking": false} applied for gravity-custom', type: 'log-info' },
        { text: '[WARNING] HITL: Mode Build awaiting asyncio.Event decision for edit_file', type: 'log-warning' },
        { text: '[INFO] Hybrid Memory: FTS5 + nomic-embed-text-v2-moe cosine search ready', type: 'log-system' },
        { text: '[SUCCESS] DocAuditor: PDF audit_document + inspect_pdf completed (0 hallucinations)', type: 'log-success' },
        { text: '[INFO] FastMCP Plugin OBS WebSocket v5: CONNECTED (0 RAM when idle)', type: 'log-info' },
        { text: '[DEBUG] FileHistory: SQLite snapshot saved before surgical edit', type: 'log-system' },
        { text: '[INFO] APScheduler: Cron job persistence verified in SQLite', type: 'log-info' },
        { text: '[CRITICAL] HITL: Intercepted "git push origin main --force" command - enqueued', type: 'log-error' },
        { text: '[INFO] Active Session Manager: Cache index synced with _cache.sqlite', type: 'log-system' },
        { text: '[SUCCESS] Revenue module: CPA links injected dynamically in scene metadata', type: 'log-success' }
    ];

    const generateLiveLog = () => {
        if (isLogsPaused || !logsScreen) return;

        const randomLog = logPool[Math.floor(Math.random() * logPool.length)];
        const logRow = document.createElement('div');
        logRow.className = `log-entry ${randomLog.type}`;
        
        const timestamp = document.createElement('span');
        timestamp.className = 'log-timestamp';
        timestamp.textContent = `[${new Date().toLocaleTimeString()}]`;
        
        logRow.appendChild(timestamp);
        logRow.appendChild(document.createTextNode(` ${randomLog.text}`));
        
        logsScreen.appendChild(logRow);
        logsScreen.scrollTop = logsScreen.scrollHeight;

        // Prevent memory leak by removing old DOM nodes when over 40 logs
        const entries = logsScreen.querySelectorAll('.log-entry');
        if (entries.length > 40) {
            entries[0].remove();
        }
    };

    if (logsScreen) {
        // Run log loop every 1.5 - 3 seconds
        const runLogLoop = () => {
            const delay = Math.random() * 1500 + 1200; // between 1.2s and 2.7s
            logsTimer = setTimeout(() => {
                generateLiveLog();
                runLogLoop();
            }, delay);
        };
        runLogLoop();
    }

    if (logsPauseBtn) {
        logsPauseBtn.addEventListener('click', () => {
            isLogsPaused = !isLogsPaused;
            if (isLogsPaused) {
                logsPauseBtn.textContent = 'Reanudar Stream';
                logsPauseBtn.style.borderColor = 'var(--accent-orange)';
                logsPauseBtn.style.color = 'var(--accent-orange)';
            } else {
                logsPauseBtn.textContent = 'Pausar Stream';
                logsPauseBtn.style.borderColor = 'rgba(255,255,255,0.1)';
                logsPauseBtn.style.color = 'var(--text-secondary)';
            }
        });
    }

    if (logsClearBtn && logsScreen) {
        logsClearBtn.addEventListener('click', () => {
            logsScreen.innerHTML = `
                <div class="log-entry log-system">[SYSTEM] Log screen cleared by programmer.</div>
                <div class="log-entry log-info">[SYSTEM] Live telemetry stream listening...</div>
            `;
        });
    }


    // ==========================================
    // 13. ACCORDION FAQ LOGIC
    // ==========================================
    const faqItems = document.querySelectorAll('.faq-item');
    faqItems.forEach(item => {
        const question = item.querySelector('.faq-question');
        const answer = item.querySelector('.faq-answer');
        
        if (question && answer) {
            question.addEventListener('click', () => {
                const isActive = item.classList.contains('active');
                
                // Close all other items first
                faqItems.forEach(otherItem => {
                    if (otherItem !== item) {
                        otherItem.classList.remove('active');
                        otherItem.querySelector('.faq-answer').style.maxHeight = '0px';
                    }
                });
                
                if (isActive) {
                    item.classList.remove('active');
                    answer.style.maxHeight = '0px';
                } else {
                    item.classList.add('active');
                    // Dynamic calculation of scroll height for fluid height transition
                    answer.style.maxHeight = `${answer.scrollHeight}px`;
                }
            });
        }
    });

    // ==========================================
    // 14. DYNAMIC DASHBOARD LINK RESOLVER
    // ==========================================
    const dashboardButtons = document.querySelectorAll('#dashboard-link, .mobile-dashboard-btn');
    const isLocalHost = ['localhost', '127.0.0.1'].includes(window.location.hostname) ||
                        window.location.hostname.startsWith('192.168.') ||
                        window.location.hostname.startsWith('10.') ||
                        window.location.hostname.startsWith('100.') ||
                        window.location.port === '7860';

    dashboardButtons.forEach(btn => {
        if (isLocalHost) {
            btn.setAttribute('href', '/dashboard');
            btn.removeAttribute('target');
        } else {
            // En GitHub Pages u otro host publico, enlaza al servidor local del usuario
            btn.setAttribute('href', 'http://localhost:7860/dashboard');
            btn.setAttribute('target', '_blank');
            btn.setAttribute('rel', 'noopener noreferrer');
            btn.setAttribute('title', 'Abre tu panel local en http://localhost:7860/dashboard');
        }
    });

});
