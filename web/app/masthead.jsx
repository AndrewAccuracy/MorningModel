export default function Masthead({ en, dark, toggleLanguage, toggleTheme }) {
  const language = en ? "切换到中文界面" : "Switch interface to English";
  const theme = en ? (dark ? "Light mode" : "Dark mode") : (dark ? "切换到浅色模式" : "切换到深色模式");
  return (
    <nav className="masthead">
      <div className="imprint" lang="en" role="group" aria-label="FRAME">
        {["Finance", "Research", "AI", "Markets", "Economy"].map(word => (
          <span key={word}>{word}</span>
        ))}
      </div>
      <b>Folio</b>
      <div className="utilities">
        <button onClick={toggleLanguage} aria-label={language} title={language}>
          {en ? "中" : "EN"}
        </button>
        <button onClick={toggleTheme} aria-label={theme} title={theme}>
          <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24"
            fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
            {dark ? <>
              <circle cx="12" cy="12" r="4" />
              <path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.4 1.4m11.2 11.2L19 19M5 19l1.4-1.4M17.6 6.4 19 5" />
            </> : <path d="M21 14A9.3 9.3 0 0 1 10 3a9.3 9.3 0 1 0 11 11Z" />}
          </svg>
        </button>
      </div>
    </nav>
  );
}
