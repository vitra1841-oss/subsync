import { useState, useRef, useEffect } from "react"
import axios from "axios"

function hexToRgba(hex, alpha) {
  const h = hex.replace("#", "")
  const r = parseInt(h.slice(0,2), 16)
  const g = parseInt(h.slice(2,4), 16)
  const b = parseInt(h.slice(4,6), 16)
  return `rgba(${r},${g},${b},${alpha/255})`
}

const SAMPLE_WORDS = ["chữ", "kiểu", "typography", "đẹp"]

const API = "http://127.0.0.1:8000/api"
const FORMATS = ["MOV", "SRT", "ASS"]
const MODELS  = [
  { value: "small",            label: "Small  —  nhanh, nhẹ | RAM: ~1GB | VRAM: ~500MB" },
  { value: "large-v3-turbo",  label: "Large Turbo  —  chính xác nhất, khuyên dùng | RAM: ~3GB | VRAM: ~1.6GB" },
]

function App() {
  const [audioFile, setAudioFile] = useState(null)
  const [scriptText, setScriptText] = useState("")
  const [hasScript, setHasScript] = useState(true)
  const [modelSize, setModelSize] = useState("large-v3-turbo")
  const [outputFormat, setOutputFormat] = useState("MOV")

  const [presets, setPresets] = useState([])
  const [fonts, setFonts] = useState([])
  const [selectedPreset, setSelectedPreset] = useState("Warm Serif")
  const [fontName, setFontName] = useState("Fraunces (Serif đậm)")
  const [fontSize, setFontSize] = useState(62)
  const [primaryColor, setPrimaryColor] = useState("#F5F0E8")
  const [highlightColor, setHighlightColor] = useState("#FF6B35")
  const [outlineColor, setOutlineColor] = useState("#1A1A1A")
  const [outlineWidth, setOutlineWidth] = useState(2.0)
  const [bgEnabled, setBgEnabled] = useState(true)
  const [bgColor, setBgColor] = useState("#1A1A1A")
  const [bgOpacity, setBgOpacity] = useState(200)
  const [bgRadius, setBgRadius] = useState(6)
  const [uploadedFont, setUploadedFont] = useState(null)
  const [displayMode, setDisplayMode] = useState("chunk")
  const [darkMode, setDarkMode] = useState(true)
  const [device, setDevice] = useState("cpu")

  const [customPresets, setCustomPresets] = useState([])
  const [showSaveInput, setShowSaveInput] = useState(false)
  const [saveName, setSaveName] = useState("")

  const canvasRef = useRef(null)
  const [isGenerating, setIsGenerating] = useState(false)
  const [progressMsg, setProgressMsg] = useState("")
  const [progressPct, setProgressPct] = useState(0)
  const [taskId, setTaskId] = useState(null)
  const [downloadUrl, setDownloadUrl] = useState(null)
  const [downloadName, setDownloadName] = useState("")
  const [error, setError] = useState(null)

  const fontInputRef = useRef(null)

  useEffect(() => {
    axios.get(`${API}/presets`).then(res => {
      setPresets(res.data.presets)
      setFonts(res.data.fonts)
    }).catch(() => {})

    // fetch device info
    axios.get(`${API}/device`).then(res => {
      if (res && res.data && res.data.device) setDevice(res.data.device)
    }).catch(() => {})
  }, [])

  useEffect(() => {
    try {
      const saved = JSON.parse(localStorage.getItem("subsync_custom_presets"))
      if (Array.isArray(saved)) setCustomPresets(saved)
    } catch {}
  }, [])

  useEffect(() => {
    if (presets.length === 0) return
    const p = presets.find(p => p.name === selectedPreset) || customPresets.find(p => p.name === selectedPreset)
    if (p) {
      setDisplayMode(p.display_mode || "chunk")
      setFontName(p.font)
      setFontSize(p.font_size)
      setPrimaryColor(p.primary_color)
      setHighlightColor(p.highlight_color || p.primary_color)
      setOutlineColor(p.outline_color)
      setOutlineWidth(p.outline_width)
      setBgEnabled(p.bg_enabled)
      setBgColor(p.bg_color)
      setBgOpacity(p.bg_opacity)
      setBgRadius(p.bg_radius)
    }
  }, [presets])

  useEffect(() => {
    if (!taskId) return

    const es = new EventSource(`${API}/generate/progress/${taskId}`)
    es.onmessage = (e) => {
      const d = JSON.parse(e.data)
      setProgressMsg(d.msg)
      setProgressPct(d.pct * 100)

      if (d.status === "done") {
        setDownloadUrl(`${API}/generate/download/${taskId}`)
        const baseName = audioFile?.name?.replace(/\.[^/.]+$/, "") || "subtitle"
        setDownloadName(`${baseName}_captions.${outputFormat.toLowerCase()}`)
        setIsGenerating(false)
        setTaskId(null)
        es.close()
      } else if (d.status === "error") {
        if (d.msg === "Hết bộ nhớ RAM") {
          setError("OUT_OF_MEMORY")
        } else {
          setError(d.msg || "Có lỗi xảy ra")
        }
        setIsGenerating(false)
        setTaskId(null)
        es.close()
      } else if (d.status === "cancelled") {
        setError("CANCELLED")
        setIsGenerating(false)
        setTaskId(null)
        es.close()
      }
    }
    es.onerror = () => {
      setError("Mất kết nối")
      setIsGenerating(false)
      setTaskId(null)
      es.close()
    }

    return () => es.close()
  }, [taskId])

  function handlePresetClick(preset) {
    setSelectedPreset(preset.name)
    setDisplayMode(preset.display_mode || "chunk")
    setFontName(preset.font)
    setFontSize(preset.font_size)
    setPrimaryColor(preset.primary_color)
    setHighlightColor(preset.highlight_color || preset.primary_color)
    setOutlineColor(preset.outline_color)
    setOutlineWidth(preset.outline_width)
    setBgEnabled(preset.bg_enabled)
    setBgColor(preset.bg_color)
    setBgOpacity(preset.bg_opacity)
    setBgRadius(preset.bg_radius)
  }

  function clearPreset() {
    setSelectedPreset("Tùy chỉnh")
  }

  function persistCustomPresets(list) {
    localStorage.setItem("subsync_custom_presets", JSON.stringify(list))
    setCustomPresets(list)
  }

  function handleSavePreset() {
    const name = saveName.trim()
    if (!name) return
    const preset = {
      name,
      group: "custom",
      display_mode: displayMode,
      font: fontName,
      font_size: fontSize,
      primary_color: primaryColor,
      highlight_color: highlightColor,
      outline_color: outlineColor,
      outline_width: outlineWidth,
      bg_enabled: bgEnabled,
      bg_color: bgColor,
      bg_opacity: bgOpacity,
      bg_radius: bgRadius,
      _custom: true,
    }
    persistCustomPresets([...customPresets, preset])
    setShowSaveInput(false)
    setSaveName("")
    setSelectedPreset(name)
  }

  function handleDeleteCustomPreset(name) {
    persistCustomPresets(customPresets.filter(p => p.name !== name))
    if (selectedPreset === name) setSelectedPreset("Tùy chỉnh")
  }

  const previewDeps = [fontName, fontSize, primaryColor, highlightColor, outlineColor, outlineWidth, bgEnabled, bgColor, bgOpacity, bgRadius, uploadedFont, displayMode]

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return

    let cancelled = false
    let animId = null

    const stamp = Date.now()
    let family = `pf-${stamp}`
    ;(async () => {
      try {
        let buf
        if (uploadedFont) {
          buf = await uploadedFont.arrayBuffer()
        } else {
          const res = await axios.get(`${API}/font`, { params: { name: fontName }, responseType: "arraybuffer" })
          buf = res.data
        }
        const ff = new FontFace(family, buf)
        await ff.load()
        document.fonts.add(ff)
        await document.fonts.ready
      } catch {
        family = "sans-serif"
      }
      if (cancelled) return

      const W = 960
      const H = fontSize * 2.5
      canvas.width = W
      canvas.height = H
      const ctx = canvas.getContext("2d")
      ctx.textBaseline = "alphabetic"

      let activeIdx = 0
      let lastSwitch = 0

      function frame(now) {
        if (cancelled) return
        const interval = isWordMode ? 700 : 600
        if (now - lastSwitch > interval) {
          activeIdx = (activeIdx + 1) % SAMPLE_WORDS.length
          lastSwitch = now
        }

        ctx.clearRect(0, 0, W, H)
        ctx.font = `${fontSize}px ${family}`

        if (isWordMode) {
          const wordText = SAMPLE_WORDS[activeIdx]
          const m = ctx.measureText(wordText)
          const w = m.width
          const asc = m.actualBoundingBoxAscent
          const desc = m.actualBoundingBoxDescent
          const x = (W - w) / 2
          const PAD = 20
          const y = PAD + asc
          const textTop = y - asc

          if (bgEnabled) {
            const pad = 8
            const pillX = x - pad
            const pillY = textTop - 4
            const pillW = w + pad * 2
            const pillH = asc + desc + 8
            ctx.fillStyle = hexToRgba(bgColor, bgOpacity)
            ctx.beginPath()
            ctx.roundRect(pillX, pillY, pillW, pillH, bgRadius)
            ctx.fill()
          }

          if (outlineWidth > 0) {
            ctx.strokeStyle = outlineColor
            ctx.lineWidth = outlineWidth * 2
            ctx.lineJoin = "round"
            ctx.strokeText(wordText, x, y)
          }
          ctx.fillStyle = primaryColor
          ctx.fillText(wordText, x, y)
        } else {
          const fullText = SAMPLE_WORDS.join(" ")
          const totalW = ctx.measureText(fullText).width
          const fullAsc = ctx.measureText(fullText).actualBoundingBoxAscent
          let x = (W - totalW) / 2
          const PAD = 20
          const y = PAD + fullAsc

          for (let i = 0; i < SAMPLE_WORDS.length; i++) {
            const wordText = i === SAMPLE_WORDS.length - 1 ? SAMPLE_WORDS[i] : SAMPLE_WORDS[i] + " "
            const isActive = i === activeIdx
            const m = ctx.measureText(wordText)
            const w = m.width
            const asc = m.actualBoundingBoxAscent
            const desc = m.actualBoundingBoxDescent
            const textTop = y - asc

            if (bgEnabled && isActive) {
              const pillX = x - 8
              const pillY = textTop - 4
              const pillW = w + 4
              const pillH = asc + desc + 8
              ctx.fillStyle = hexToRgba(bgColor, bgOpacity)
              ctx.beginPath()
              ctx.roundRect(pillX, pillY, pillW, pillH, bgRadius)
              ctx.fill()
            }

            if (outlineWidth > 0) {
              ctx.strokeStyle = outlineColor
              ctx.lineWidth = outlineWidth * 2
              ctx.lineJoin = "round"
              ctx.strokeText(wordText, x, y)
            }

            ctx.fillStyle = isActive ? highlightColor : primaryColor
            ctx.fillText(wordText, x, y)

            x += w
          }
        }

        animId = requestAnimationFrame(frame)
      }

      animId = requestAnimationFrame(frame)
    })()

    return () => {
      cancelled = true
      if (animId) cancelAnimationFrame(animId)
    }
  }, previewDeps)

  async function handleGenerate() {
    if (!audioFile) { setError("Vui lòng chọn file audio/video"); return }
    if (hasScript && !scriptText.trim()) { setError("Vui lòng nhập script"); return }

    setIsGenerating(true)
    setError(null)
    setDownloadUrl(null)
    setDownloadName("")
    setProgressPct(0)
    setProgressMsg("Đang khởi tạo...")

    try {
      const fd = new FormData()
      fd.append("audio_file", audioFile)
      fd.append("script_text", hasScript ? (scriptText || " ") : " ")
      fd.append("model_size", modelSize)
      fd.append("output_format", outputFormat)

      fd.append("font_display_name", fontName)
      fd.append("font_size", String(fontSize))
      fd.append("primary_color", primaryColor)
      fd.append("highlight_color", highlightColor)
      fd.append("outline_color", outlineColor)
      fd.append("outline_width", String(outlineWidth))
      fd.append("bg_enabled", bgEnabled ? "true" : "false")
      fd.append("bg_color", bgColor)
      fd.append("bg_opacity", String(bgOpacity))
      fd.append("bg_radius", String(bgRadius))
      fd.append("display_mode", displayMode)
      if (uploadedFont) {
        fd.append("uploaded_font", uploadedFont)
      }

      const res = await axios.post(`${API}/generate`, fd)
      setTaskId(res.data.task_id)
    } catch {
      setError("Có lỗi xảy ra")
      setIsGenerating(false)
    }
  }

  async function handleCancel() {
    if (!taskId) return
    try {
      await axios.post(`${API}/generate/cancel/${taskId}`)
    } catch {} // ignore
  }

  const ACCEPTED_EXTS = [".mp3",".wav",".flac",".ogg",".m4a",".aac",".wma",".mp4",".mkv",".avi",".mov",".webm",".m4v",".flv",".ts"]

  function handleDrop(e) {
    e.preventDefault()
    const file = e.dataTransfer.files[0]
    if (!file) return
    const ext = "." + file.name.split(".").pop().toLowerCase()
    if (!ACCEPTED_EXTS.includes(ext)) {
      setError(`Định dạng ${ext} không được hỗ trợ`)
      return
    }
    setError(null)
    setAudioFile(file)
  }

  function handleDragOver(e) {
    e.preventDefault()
  }

  const styleDisabled = outputFormat === "SRT"
  const isAss = outputFormat === "ASS"
  const isWordMode = displayMode === "word"

  return (
    <div className="h-screen bg-gray-950 text-white flex flex-col" data-theme={darkMode ? "dark" : "light"}>
      <header className="flex items-center justify-between px-6 py-3 bg-gray-900 border-b border-gray-800 shrink-0">
        <div className="text-xl font-bold">🎬 SubSync</div>
        <button
          onClick={() => setDarkMode(!darkMode)}
          className={`px-3 py-1.5 text-sm rounded-lg border transition flex items-center gap-1.5 ${
            darkMode
              ? "border-gray-700 text-gray-300 hover:border-gray-500 hover:text-white"
              : "border-gray-300 text-gray-600 hover:border-gray-500 hover:text-gray-900"
          }`}
          title={darkMode ? "Chuyển sang chế độ sáng" : "Chuyển sang chế độ tối"}
        >
          <span className="text-base leading-none">{darkMode ? "☀️" : "🌙"}</span>
          <span className="text-xs">{darkMode ? "Sáng" : "Tối"}</span>
        </button>
      </header>

      <div className="flex-1 flex gap-6 p-6 overflow-hidden min-h-0">
        <div className="w-96 flex flex-col gap-4 shrink-0 overflow-y-auto">
          <div className="bg-gray-900 rounded-xl p-4 border border-gray-800">
            <p className="text-xs text-gray-400 uppercase tracking-wide mb-2">Upload âm thanh</p>
            <div
              onDrop={handleDrop}
              onDragOver={handleDragOver}
              onClick={() => document.getElementById("audio-input").click()}
              className="group border-2 border-dashed border-gray-700 rounded-xl p-6 text-center cursor-pointer transition-all duration-200 hover:border-accent/50 hover:bg-accent/5"
            >
              {audioFile ? (
                <div className="flex flex-col items-center gap-2">
                  <svg className="w-8 h-8 text-accent" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" /></svg>
                  <p className="text-sm text-gray-200 font-medium truncate max-w-full">{audioFile.name}</p>
                  <span className="text-xs text-gray-500 bg-gray-800 px-2 py-0.5 rounded-full">{audioFile.type || "File"}</span>
                </div>
              ) : (
                <div className="flex flex-col items-center gap-2">
                  <svg className="w-8 h-8 text-gray-500 group-hover:text-accent/70 transition-colors" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12" /></svg>
                  <p className="text-sm text-gray-500 group-hover:text-gray-300 transition-colors">Kéo thả file audio/video hoặc click để chọn</p>
                </div>
              )}
            </div>
            <input
              id="audio-input"
              type="file"
              accept={ACCEPTED_EXTS.join(",")}
              className="hidden"
              onChange={e => { if (e.target.files[0]) { setAudioFile(e.target.files[0]); setError(null) } }}
            />
            <div className="flex items-center justify-between mt-3 mb-2">
              <p className="text-xs text-gray-400 uppercase tracking-wide">Import script chữ</p>
              <button
                onClick={() => setHasScript(!hasScript)}
                className={`w-10 h-5 rounded-full transition relative ${
                  hasScript ? "bg-accent" : "bg-gray-700"
                }`}
              >
                <div className={`w-4 h-4 bg-white rounded-full absolute top-0.5 transition ${
                  hasScript ? "left-5" : "left-0.5"
                }`} />
              </button>
            </div>
            <p className="text-[10px] text-gray-500 mb-1">{hasScript ? "Có script" : "Không có script"}</p>
            {hasScript ? (
              <textarea
                value={scriptText}
                onChange={e => { setScriptText(e.target.value); setError(null) }}
                rows={8}
                placeholder="Dán script vào đây, mỗi dòng một câu..."
                className="w-full bg-gray-800 border border-gray-700 rounded-lg p-3 text-sm text-white placeholder-gray-500 resize-none"
              />
            ) : (
              <div className="bg-amber-400/10 border border-amber-400/30 rounded-lg px-4 py-3 text-sm text-amber-300">
                Không có script: chất lượng giảm đáng kể. Khuyên dùng Large Turbo để bù chất lượng.
              </div>
            )}
          </div>

          <div className={`bg-gray-900 rounded-xl p-4 border border-gray-800 flex flex-col gap-4 ${styleDisabled ? "opacity-40 pointer-events-none" : ""}`}>
              <div className={isAss ? "opacity-40 pointer-events-none" : ""}>
                <p className="text-xs text-gray-400 uppercase tracking-wide mb-2">Chế độ hiển thị</p>
                <div className="flex gap-2 mb-3">
                  <button
                    onClick={() => {
                      const first = presets.find(p => p.group === "chunk")
                      if (first) handlePresetClick(first)
                    }}
                    className={`flex-1 py-1.5 text-xs rounded-lg border transition ${
                      !isWordMode ? "border-accent text-accent bg-accent/10" : "border-gray-700 text-gray-400"
                    }`}
                  >
                    Cụm chữ
                  </button>
                  <button
                    onClick={() => {
                      const first = presets.find(p => p.group === "word")
                      if (first) handlePresetClick(first)
                    }}
                    className={`flex-1 py-1.5 text-xs rounded-lg border transition ${
                      isWordMode ? "border-accent text-accent bg-accent/10" : "border-gray-700 text-gray-400"
                    }`}
                  >
                    Từng chữ
                  </button>
                </div>

                {(!isWordMode ? presets.filter(p => p.group === "chunk") : presets.filter(p => p.group === "word")).map(p => (
                  <button
                    key={p.name}
                    onClick={() => handlePresetClick(p)}
                    className={`w-full mb-1.5 px-3 py-2 text-xs rounded-lg border transition text-left flex items-center justify-between ${
                      selectedPreset === p.name
                        ? "border-accent text-accent bg-accent/10"
                        : "border-gray-700 text-gray-400 hover:border-gray-500"
                    }`}
                  >
                    {p.name}
                  </button>
                ))}

                {customPresets.length > 0 && (
                  <div className="mb-1.5">
                    <p className="text-[10px] text-gray-500 uppercase tracking-wide mb-1">Preset của bạn</p>
                    {customPresets.map(p => (
                      <div key={p.name} className="flex items-center gap-1 mb-1.5">
                        <button
                          onClick={() => handlePresetClick(p)}
                          className={`flex-1 px-3 py-2 text-xs rounded-lg border transition text-left flex items-center justify-between ${
                            selectedPreset === p.name
                              ? "border-accent text-accent bg-accent/10"
                              : "border-gray-700 text-gray-400 hover:border-gray-500"
                          }`}
                        >
                          <span className="flex items-center gap-1.5">
                            {p.name}
                            <span className="text-[9px] text-gray-500 border border-gray-600 rounded px-1 leading-tight">Của bạn</span>
                          </span>
                        </button>
                        <button
                          onClick={() => handleDeleteCustomPreset(p.name)}
                          className="text-gray-500 hover:text-red-400 transition text-sm leading-none px-1"
                          title="Xóa preset"
                        >
                          ×
                        </button>
                      </div>
                    ))}
                  </div>
                )}
                <div className="border-t border-gray-800 pt-2 mt-0">
                  <button
                    onClick={clearPreset}
                    className={`w-full px-3 py-2 text-xs rounded-lg border transition flex items-center gap-2 ${
                      selectedPreset === "Tùy chỉnh"
                        ? "border-accent text-accent bg-accent/10"
                        : "border-gray-700/50 text-gray-500 hover:border-gray-500 hover:text-gray-300"
                    }`}
                  >
                    <svg className="w-3.5 h-3.5 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.066 2.573c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.573 1.066c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.066-2.573c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z" /><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" /></svg>
                    Tùy chỉnh
                  </button>
                </div>
              </div>

              <div>
                <p className="text-xs text-gray-400 uppercase tracking-wide mb-2">Font chữ</p>
                <select
                  value={fontName}
                  onChange={e => { setFontName(e.target.value); setSelectedPreset("Tùy chỉnh") }}
                  className="w-full bg-gray-800 border border-gray-700 rounded px-2 py-1.5 text-sm text-gray-300 mb-2"
                >
                  {fonts.map(f => (
                    <option key={f} value={f}>{f}</option>
                  ))}
                </select>
                <div className="mb-2">
                  <p className="text-xs text-gray-500 mb-1">Cỡ chữ: {fontSize}</p>
                  <input
                    type="range"
                    min={20} max={80} step={2}
                    value={fontSize}
                    onChange={e => { setFontSize(Number(e.target.value)); setSelectedPreset("Tùy chỉnh") }}
                    className="w-full accent-accent"
                  />
                </div>
                <div>
                  <button
                    onClick={() => fontInputRef.current?.click()}
                    className={`w-full px-3 py-1.5 text-xs bg-gray-800 border border-gray-700 rounded-lg text-gray-300 transition ${isAss || styleDisabled ? "opacity-40 pointer-events-none" : "hover:bg-gray-700"}`}
                  >
                    {uploadedFont ? uploadedFont.name : "Upload font (.ttf / .otf)"}
                  </button>
                  <input
                    ref={fontInputRef}
                    type="file"
                    accept=".ttf,.otf"
                    className="hidden"
                    onChange={e => { if (e.target.files[0]) { setUploadedFont(e.target.files[0]); setSelectedPreset("Tùy chỉnh") } }}
                  />
                </div>
              </div>

              <div>
                <p className="text-xs text-gray-400 uppercase tracking-wide mb-2">Màu sắc</p>
                <div className="flex justify-between">
                  {[
                    { label: "Màu chữ", value: primaryColor, set: setPrimaryColor, hide: false },
                    { label: "Màu highlight", value: highlightColor, set: setHighlightColor, hide: isWordMode },
                    { label: "Màu viền", value: outlineColor, set: setOutlineColor, hide: false },
                  ].filter(c => !c.hide).map(c => {
                    const pickerDisabled = (c.label === "Màu highlight" && isAss) || styleDisabled
                    return (
                      <div key={c.label} className="flex flex-col items-center gap-1">
                        <label className="text-xs text-gray-500">{c.label}</label>
                        <div
                          className="w-8 h-8 rounded border border-gray-600 cursor-pointer"
                          style={{ backgroundColor: c.value }}
                          onClick={() => {
                            if (pickerDisabled) return
                            const inp = document.createElement("input")
                            inp.type = "color"
                            inp.value = c.value
                            inp.oninput = () => { c.set(inp.value); setSelectedPreset("Tùy chỉnh") }
                            inp.click()
                          }}
                        />
                      </div>
                    )
                  })}
                </div>
                {isWordMode && (
                  <p className="text-[10px] text-gray-500 mt-1 italic">(Chế độ từng chữ không dùng màu highlight)</p>
                )}
              </div>

              <div>
                <p className="text-xs text-gray-500 mb-1">
                  {outlineWidth === 0 ? "Độ dày viền (không viền)" : `Độ dày viền: ${outlineWidth}`}
                </p>
                <input
                  type="range"
                  min={0} max={5} step={0.5}
                  value={outlineWidth}
                    onChange={e => { setOutlineWidth(Number(e.target.value)); setSelectedPreset("Tùy chỉnh") }}
                  className="w-full accent-accent"
                />
              </div>

              <div className={isAss ? "opacity-40 pointer-events-none" : ""}>
                <div className="flex items-center justify-between mb-2">
                  <p className="text-xs text-gray-400 uppercase tracking-wide">Nền pill</p>
                  <button
                    onClick={() => { setBgEnabled(!bgEnabled); setSelectedPreset("Tùy chỉnh") }}
                    className={`w-10 h-5 rounded-full transition relative ${
                      bgEnabled ? "bg-accent" : "bg-gray-700"
                    }`}
                  >
                    <div className={`w-4 h-4 bg-white rounded-full absolute top-0.5 transition ${
                      bgEnabled ? "left-5" : "left-0.5"
                    }`} />
                  </button>
                </div>
                <div className={`flex flex-col gap-3 ${bgEnabled ? "" : "opacity-40 pointer-events-none"}`}>
                  <div className="flex items-center gap-2">
                    <label className="text-xs text-gray-500">Màu nền</label>
                    <div
                      className="w-8 h-8 rounded border border-gray-600 cursor-pointer"
                      style={{ backgroundColor: bgColor }}
                      onClick={() => {
                        const inp = document.createElement("input")
                        inp.type = "color"
                        inp.value = bgColor
                        inp.oninput = () => { setBgColor(inp.value); setSelectedPreset("Tùy chỉnh") }
                        inp.click()
                      }}
                    />
                  </div>
                  <div>
                    <p className="text-xs text-gray-500 mb-1">Opacity: {bgOpacity}</p>
                    <input type="range" min={0} max={255} step={5} value={bgOpacity}
                      onChange={e => { setBgOpacity(Number(e.target.value)); setSelectedPreset("Tùy chỉnh") }}
                      className="w-full accent-accent" />
                  </div>
                  <div>
                    <p className="text-xs text-gray-500 mb-1">Bo góc: {bgRadius}</p>
                    <input type="range" min={0} max={30} step={2} value={bgRadius}
                      onChange={e => { setBgRadius(Number(e.target.value)); setSelectedPreset("Tùy chỉnh") }}
                      className="w-full accent-accent" />
                  </div>
                </div>
              </div>

              <div className="border-t border-gray-800 pt-3 mt-2">
                {showSaveInput ? (
                  <div className="flex items-center gap-2">
                    <input
                      value={saveName}
                      onChange={e => setSaveName(e.target.value)}
                      placeholder="Tên preset..."
                      className="flex-1 bg-gray-800 border border-gray-700 rounded px-2 py-1.5 text-xs text-white placeholder-gray-500 outline-none focus:border-accent"
                      autoFocus
                      onKeyDown={e => { if (e.key === "Enter") handleSavePreset(); if (e.key === "Escape") { setShowSaveInput(false); setSaveName("") } }}
                    />
                    <button onClick={handleSavePreset} className="px-2.5 py-1.5 text-xs bg-accent text-black rounded font-medium hover:brightness-110 transition">Lưu</button>
                    <button onClick={() => { setShowSaveInput(false); setSaveName("") }} className="px-2.5 py-1.5 text-xs border border-gray-700 text-gray-400 rounded hover:text-white transition">Hủy</button>
                  </div>
                ) : (
                  <button
                    onClick={() => setShowSaveInput(true)}
                    className="w-full py-2 text-xs border border-dashed border-gray-700 text-gray-400 rounded-lg hover:border-gray-500 hover:text-white transition"
                  >
                    + Lưu preset hiện tại
                  </button>
                )}
              </div>

            </div>
        </div>

        <div className="flex-1 flex flex-col gap-4">
          <div className="bg-gray-900 rounded-xl border border-gray-800 overflow-hidden">
            <p className="text-xs text-gray-500 px-4 pt-3 pb-1 uppercase tracking-wide">Preview</p>
            <canvas
              ref={canvasRef}
              className="w-full h-auto"
            />
          </div>

          <div className="bg-gray-900 rounded-xl border border-gray-800 p-4 flex flex-col gap-3">
            <div className="flex gap-3">
              <div className="flex rounded-lg overflow-hidden border border-gray-700">
                {FORMATS.map(f => (
                  <button
                    key={f}
                    onClick={() => setOutputFormat(f)}
                    className={`px-4 py-2 text-sm font-medium transition ${
                      outputFormat === f
                        ? "bg-accent text-black"
                        : "bg-gray-800 text-gray-300 hover:bg-gray-700"
                    }`}
                  >
                    {f}
                  </button>
                ))}
              </div>

              <select
                value={modelSize}
                onChange={e => setModelSize(e.target.value)}
                className={`flex-1 bg-gray-800 border rounded-lg px-3 py-2 text-sm text-gray-300 ${
                  !hasScript ? "border-amber-500/60" : "border-gray-700"
                }`}
              >
                {MODELS.map(m => (
                  <option key={m.value} value={m.value}>{m.label}</option>
                ))}
              </select>
              <div className="ml-2 flex items-center">
                {device === "cuda" ? (
                  <span className="text-xs px-2 py-1 rounded bg-green-500 text-black font-medium">GPU</span>
                ) : (
                  <span className="text-xs px-2 py-1 rounded bg-gray-600 text-white font-medium">CPU</span>
                )}
              </div>
            </div>

            <button
              onClick={handleGenerate}
              disabled={isGenerating}
              className="w-full py-3 text-base font-bold rounded-xl transition disabled:opacity-50 bg-accent text-black hover:brightness-110"
            >
              ▶ Tạo phụ đề
            </button>
          </div>

          {error === "OUT_OF_MEMORY" && (
            <div className="bg-red-400/10 border border-red-400/30 rounded-xl px-5 py-4 text-sm">
              <div className="flex items-start justify-between">
                <div className="flex items-center gap-2 font-semibold text-red-400">
                  <svg className="w-5 h-5 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" /></svg>
                  Hết bộ nhớ RAM
                </div>
                <button onClick={() => setError(null)} className="text-gray-500 hover:text-white transition">
                  <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" /></svg>
                </button>
              </div>
              <p className="text-gray-300 mt-1 ml-7">Máy tính không đủ RAM để chạy model này. Vui lòng chọn model Small hoặc đóng bớt ứng dụng khác rồi thử lại.</p>
            </div>
          )}
          {error && error !== "OUT_OF_MEMORY" && error !== "CANCELLED" && (
            <div className="flex items-start gap-2 bg-red-400/10 border border-red-400/30 rounded-xl px-4 py-3 text-sm">
              <svg className="w-5 h-5 shrink-0 mt-0.5 text-red-400" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" /></svg>
              <p className="text-red-400 flex-1">{error}</p>
              <button onClick={() => setError(null)} className="text-gray-500 hover:text-white transition shrink-0">
                <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" /></svg>
              </button>
            </div>
          )}
          {error === "CANCELLED" && (
            <p className="text-yellow-400 text-sm bg-yellow-400/10 border border-yellow-400/30 rounded-lg px-4 py-2">Đã hủy</p>
          )}

          {downloadUrl && (
            <button
              onClick={async () => {
                try {
                  const taskId = downloadUrl.split("/").pop()
                  const url = `http://localhost:8000/api/generate/download/${taskId}`

                  if (window.pywebview !== undefined) {
                    const res = await fetch(`${API}/generate/save/${taskId}`)
                    const data = await res.json()
                    if (data.cancelled) return
                    if (data.error) alert("Lỗi: " + data.error)
                  } else {
                    const a = document.createElement("a")
                    a.href = url
                    a.download = downloadName
                    document.body.appendChild(a)
                    a.click()
                    document.body.removeChild(a)
                  }
                } catch {
                  setError("Không thể tải file")
                }
              }}
              className="block w-full py-3 bg-accent text-black font-semibold text-center rounded-xl hover:brightness-110 transition"
            >
              ⬇ Tải xuống {downloadName}
            </button>
          )}
        </div>
      </div>

      {isGenerating && (
        <div className="fixed inset-0 z-50 flex items-center justify-center backdrop-blur-sm bg-black/60">
          <div className="bg-gray-900 rounded-2xl p-8 w-96 shadow-2xl text-center">
            <p className="text-lg font-medium mb-2">Đang xử lý...</p>
            <p className="text-sm text-gray-300 mb-4 animate-pulse">{progressMsg}</p>
            <div className="w-full bg-gray-800 rounded-full h-3 mb-2 overflow-hidden">
              <div
                className="bg-accent h-3 rounded-full transition-all duration-300 ease-out"
                style={{ width: `${Math.max(1, progressPct)}%` }}
              />
            </div>
            <p className="text-xs text-gray-500 mb-6">{Math.round(progressPct)}%</p>
            <button
              onClick={handleCancel}
              className="px-6 py-2 text-sm font-medium rounded-lg border border-red-500/50 text-red-400 hover:bg-red-500/10 transition"
            >
              Hủy
            </button>
          </div>
        </div>
      )}
    </div>
  )
}

export default App
