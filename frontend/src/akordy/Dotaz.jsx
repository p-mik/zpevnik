import './Taby.css'

// Vlastní potvrzovací dialog (místo window.confirm).
export default function Dotaz({ text, potvrdit, onPotvrdit, onZrusit }) {
  return (
    <div
      className="tab-prekryv tab-prekryv-horni"
      onKeyDown={(e) => {
        if (e.key !== 'Escape') return
        e.stopPropagation()
        onZrusit()
      }}
    >
      <div className="tab-okno tab-okno-male" role="alertdialog" aria-label={text}>
        <p className="tab-dotaz-text">{text}</p>
        <div className="tab-okno-akce">
          <button type="button" className="btn btn-secondary" onClick={onZrusit} autoFocus>
            Zpět
          </button>
          <button type="button" className="btn btn-primary" onClick={onPotvrdit}>
            {potvrdit}
          </button>
        </div>
      </div>
    </div>
  )
}
