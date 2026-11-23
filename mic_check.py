"""Pre-interview microphone check.

NOT ported from anywhere. The Conversations-at-Scale repo
(github.com/friedrichgeiecke/interviews) has no microphone test: its only
mic-related code is `st.audio_input`, the widget that records each answer, plus a
line of instructions warning that voice input may not work on some browsers.
Confirmed by reading interview.py, full_voice_interview.py, utils.py and
config.py, which are all the Python it contains. This is therefore written for
this platform rather than copied.

WHY IT EXISTS. Voice is the only modality here: there is no typing fallback, so a
participant whose microphone does not work cannot complete the study at all, and
step_live tells them to return the study on Prolific. Better that they find out
before the interview than four minutes into a conversation nobody can hear.

WHY IT IS EMBEDDED THIS WAY. Rendered with streamlit.components.v1.html, the same
mechanism live_voice uses for the ElevenLabs widget, so getUserMedia is called
from the same kind of component iframe the interview runs in. Microphone
permission is granted per browsing context, so a check run in the main Streamlit
document (st.audio_input, say) would prove less about the widget. That the widget
already works in this app is what establishes that component iframes here are
allowed to use the microphone at all. Note this is strong evidence, not proof: if
the widget mounts its own nested frame, that frame is one level deeper than this
check.

WHY NOTHING IS RECORDED. components.html is one-way. JavaScript inside it cannot
return a value to Python without a bidirectional custom component, which needs a
JS build step. So the result stays in the browser and the session record says
nothing about it. Anything this step could store would be self-report rather than
measurement, so a completed interview remains the only evidence that a
participant's microphone worked.

NOTHING LEAVES THE BROWSER. The audio is read frame by frame for a level
measurement and discarded; it is never recorded, uploaded or persisted. The
smoke test asserts that (no fetch, no MediaRecorder, no socket).

WHY IT RELEASES THE DEVICE THE MOMENT IT SUCCEEDS. This renders on the interview
page, above the widget, so both want the same input at the same time. Browsers
generally share a capture device across contexts, but Windows exclusive-mode
drivers and some Bluetooth headsets do not, and that failure would present
exactly like the failure this check exists to catch. So the stream is dropped as
soon as speech is detected, and also on timeout, on a second tap and on pagehide.
Streamlit tears the iframe down on the next rerun as a backstop.
"""
import streamlit.components.v1 as components

# Root-mean-square amplitude, 0-1, taken as "we can hear you". Speech into a
# laptop's built-in microphone sits well above this; room noise sits below it.
# Raise it if the check passes on silence, lower it if quiet speakers fail.
_SPEECH_RMS = 0.03

# How long the check listens before giving up and releasing the microphone.
_TIMEOUT_MS = 20000

_TEMPLATE = """
<style>html,body{margin:0;padding:0;}</style>
<div id="mc-root" style="font-family:'Source Sans Pro',-apple-system,
     BlinkMacSystemFont,'Segoe UI',sans-serif;color:#31333f;">

  <button id="mc-btn" type="button"
    style="font:inherit;font-weight:600;padding:0.5rem 1rem;background:#fff;
           border:1px solid rgba(49,51,63,0.2);border-radius:0.5rem;
           color:#31333f;cursor:pointer;">Tester mon microphone</button>

  <div style="margin-top:1rem;height:14px;width:100%;max-width:420px;
              background:rgba(49,51,63,0.1);border-radius:7px;overflow:hidden;">
    <div id="mc-bar" style="height:100%;width:0%;background:#31333f;
                            transition:width 60ms linear;"></div>
  </div>

  <p id="mc-msg" style="margin:0.75rem 0 0;min-height:2.8em;line-height:1.4;"></p>
  <p id="mc-dev" style="margin:0;font-size:0.8rem;opacity:0.6;"></p>
</div>

<script>
(function () {
  var SPEECH_RMS = __SPEECH_RMS__;
  var TIMEOUT_MS = __TIMEOUT_MS__;

  var btn = document.getElementById("mc-btn");
  var bar = document.getElementById("mc-bar");
  var msg = document.getElementById("mc-msg");
  var dev = document.getElementById("mc-dev");

  var stream = null, ctx = null, raf = null, deadline = 0, heard = false;

  var HEARD_TEXT = "Ça fonctionne, nous vous entendons bien.";

  function say(text, colour) {
    msg.textContent = text;
    msg.style.color = colour || "#31333f";
  }

  // Every exit path comes through here, so the microphone is never left open.
  function release() {
    if (raf) { cancelAnimationFrame(raf); raf = null; }
    if (ctx) { try { ctx.close(); } catch (e) {} ctx = null; }
    if (stream) {
      stream.getTracks().forEach(function (t) { t.stop(); });
      stream = null;
    }
    bar.style.width = "0%";
    btn.disabled = false;
    btn.textContent = "Tester mon microphone";
  }

  window.addEventListener("pagehide", release);

  // Each branch names something the participant can actually go and do.
  function explain(err) {
    var name = (err && err.name) || "";
    if (name === "NotAllowedError" || name === "SecurityError") {
      return "L'accès au microphone a été bloqué. Autorisez-le depuis "
           + "l'icône située dans la barre d'adresse de votre navigateur, "
           + "puis appuyez à nouveau sur le bouton.";
    }
    if (name === "NotFoundError" || name === "OverconstrainedError") {
      return "Aucun microphone n'a été trouvé. Branchez-en un, ou connectez "
           + "un casque, puis appuyez à nouveau sur le bouton.";
    }
    if (name === "NotReadableError" || name === "AbortError") {
      return "Votre microphone est utilisé par une autre application. Fermez "
           + "tout ce qui pourrait l'utiliser, un appel vidéo par exemple, "
           + "puis appuyez à nouveau.";
    }
    return "Le microphone n'a pas pu démarrer (" + (name || "erreur inconnue")
         + "). Essayez avec un autre navigateur.";
  }

  function listen() {
    var track = stream.getAudioTracks()[0];
    if (track && track.label) { dev.textContent = "Micro utilisé : " + track.label; }

    var AudioCtor = window.AudioContext || window.webkitAudioContext;
    ctx = new AudioCtor();
    if (ctx.state === "suspended" && ctx.resume) { ctx.resume(); }

    var analyser = ctx.createAnalyser();
    analyser.fftSize = 1024;
    ctx.createMediaStreamSource(stream).connect(analyser);

    // Byte time-domain data, not float: supported everywhere including older
    // Safari, and a level reading is all this needs. Samples centre on 128.
    var buf = new Uint8Array(analyser.fftSize);

    deadline = Date.now() + TIMEOUT_MS;
    btn.textContent = "Arrêter le test";
    say("Dites maintenant quelques mots, par exemple « test, un, deux, trois ».");

    function frame() {
      analyser.getByteTimeDomainData(buf);
      var sum = 0;
      for (var i = 0; i < buf.length; i++) {
        var v = (buf[i] - 128) / 128;
        sum += v * v;
      }
      var rms = Math.sqrt(sum / buf.length);
      bar.style.width = Math.min(100, Math.round(rms * 400)) + "%";

      if (rms > SPEECH_RMS) {
        heard = true;
        say(HEARD_TEXT, "#1a7f37");
        // Let go of the device immediately rather than listening on to the
        // timeout. The interview widget is on the same page and wants the same
        // input, so this must not sit holding it open once it has its answer.
        release();
        return;
      }
      if (Date.now() > deadline) {
        release();
        if (!heard) {
          say("Aucun son n'a été capté. Vérifiez que le bon microphone est "
            + "sélectionné et qu'il n'est pas coupé, puis appuyez à nouveau "
            + "sur le bouton.",
              "#b3261e");
        }
        return;
      }
      raf = requestAnimationFrame(frame);
    }
    frame();
  }

  btn.addEventListener("click", function () {
    if (stream) {                       // second tap: stop and let go of the mic
      release();
      say(heard ? HEARD_TEXT : "Test arrêté.", heard ? "#1a7f37" : "#31333f");
      return;
    }
    heard = false;
    dev.textContent = "";

    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      say("Ce navigateur ne peut pas utiliser le microphone. Essayez avec "
        + "Chrome, Edge, Firefox ou Safari.", "#b3261e");
      return;
    }

    btn.disabled = true;
    btn.textContent = "En attente de l'autorisation...";
    say("Si votre navigateur demande l'accès au microphone, choisissez Autoriser.");

    // Promise form rather than async/await: no transpiling, works on old Safari.
    navigator.mediaDevices.getUserMedia({ audio: true }).then(function (s) {
      stream = s;
      btn.disabled = false;
      listen();
    }).catch(function (err) {
      release();
      say(explain(err), "#b3261e");
    });
  });
})();
</script>
"""


def _markup() -> str:
    """The template with the thresholds substituted in. Split out from render so
    the smoke test can assert on the shipped markup without a Streamlit runtime."""
    return (_TEMPLATE
            .replace("__SPEECH_RMS__", repr(_SPEECH_RMS))
            .replace("__TIMEOUT_MS__", str(_TIMEOUT_MS)))


def render(height: int = 190) -> None:
    """Draw the check. Returns nothing, by design: see the module docstring.

    height is the iframe, so it is fixed whitespace on the page whether the
    content fills it or not. 170 fits the button, the meter and a two-line
    message with the body margin zeroed. French text runs longer than English,
    so the default went from 170 to 190 for the same two-line layout, and the
    blocked-permission message can reach three lines on a narrow phone. NOT YET
    MEASURED in the French build: check it on a phone before fielding. The reserve matters: the longest branch
    of explain() is the blocked-permission one, and clipping the sentence that
    tells someone how to unblock their microphone would be the worst thing this
    module could do. Re-measure before trimming further, and re-measure if the
    wording grows.
    """
    components.html(_markup(), height=height)