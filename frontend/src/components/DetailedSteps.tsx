// More detailed instructions (lib/alertSteps.ts): a press opens them beneath,
// for the browser this is, and another puts them away. Closed at first, on
// every visit.
//
// The pictures are drawn here and not photographed: each shows the one button
// its step names, ringed, as the phone draws it. They are `aria-hidden`, because
// the step's own words say the same.
import { useId, useState, type ReactNode } from 'react'
import { PRODUCT_NAME } from '../brand'
import { browserHere } from '../lib/alertDevice'
import { detailedSteps, MORE_DETAIL, type From, type Part, type Picture } from '../lib/alertSteps'
import { ADD, ADD_TO_HOME_SCREEN, SHARE } from '../lib/alerts'
import { Icon, type IconName } from './Icons'

// What stands between ** and ** is what to press.
function Line({ text }: { text: string }) {
  return (
    <>
      {text.split('**').map((piece, at) =>
        at % 2 === 1 ? (
          <strong key={at} className="step-key">
            {piece}
          </strong>
        ) : (
          piece
        ),
      )}
    </>
  )
}

function Ring({ children }: { children: ReactNode }) {
  return <span className="pic-ring">{children}</span>
}

function Bar({ children }: { children: ReactNode }) {
  return <span className="pic-bar">{children}</span>
}

function Address() {
  return <span className="pic-address">web address</span>
}

function Row({ icon, children }: { icon: IconName; children: ReactNode }) {
  return (
    <span className="pic-row">
      <Ring>
        <Icon name={icon} />
        {children}
      </Ring>
    </span>
  )
}

function Ask({ no }: { no: string }) {
  return (
    <span className="pic-ask">
      <span>{PRODUCT_NAME} … notifications?</span>
      <span className="pic-answers">
        <span>{no}</span>
        <Ring>Allow</Ring>
      </span>
    </span>
  )
}

const mark = (name: IconName) => (
  <Ring>
    <Icon name={name} />
  </Ring>
)

const PICTURES: Record<Picture, ReactNode> = {
  linesBar: (
    <Bar>
      {mark('pageMenu')}
      <Address />
    </Bar>
  ),
  dotsBar: (
    <Bar>
      <Address />
      {mark('dots')}
    </Bar>
  ),
  shareBar: (
    <Bar>
      <Icon name="back" />
      {mark('share')}
      <Icon name="cards" />
    </Bar>
  ),
  shareTop: (
    <Bar>
      <Address />
      {mark('share')}
    </Bar>
  ),
  androidTop: (
    <Bar>
      <Address />
      {mark('dotsUp')}
    </Bar>
  ),
  shareRow: <Row icon="share">{SHARE}</Row>,
  addRow: <Row icon="addToHome">{ADD_TO_HOME_SCREEN}</Row>,
  viewMore: (
    <span className="pic-rounds">
      <span className="pic-round" />
      <span className="pic-round" />
      <Ring>
        <span className="pic-round">
          <Icon name="down" />
        </span>
        View More
      </Ring>
    </span>
  ),
  addTop: (
    <Bar>
      <span className="pic-address">{ADD_TO_HOME_SCREEN}</span>
      <Ring>{ADD}</Ring>
    </Bar>
  ),
  icon: <img className="pic-icon" src="/apple-touch-icon.png" alt="" width="56" height="56" />,
  askApple: <Ask no="Don't Allow" />,
  askAndroid: <Ask no="Block" />,
}

function DetailPart({ part, level }: { part: Part; level: 3 | 4 }) {
  const Heading = `h${level}` as const
  return (
    <>
      <Heading>{part.heading}</Heading>
      {part.line !== undefined && <p>{part.line}</p>}
      <ol className="steps">
        {part.steps.map((step) => (
          <li key={step.line}>
            <Line text={step.line} />
            {step.picture !== undefined && (
              <span className="step-pic" aria-hidden="true">
                {PICTURES[step.picture]}
              </span>
            )}
            {step.hint !== undefined && (
              <em>
                <Line text={step.hint} />
              </em>
            )}
          </li>
        ))}
      </ol>
    </>
  )
}

// `level` is the parts' headings': one beneath the heading they stand under.
export function DetailedSteps({ from, level = 3 }: { from: From; level?: 3 | 4 }) {
  const id = useId()
  const [open, setOpen] = useState(false)
  const [browser] = useState(browserHere)
  return (
    <div className="detail">
      <button
        type="button"
        className="link-button detail-toggle"
        aria-expanded={open}
        aria-controls={open ? id : undefined}
        onClick={() => setOpen(!open)}
      >
        {MORE_DETAIL}
        <Icon name="down" />
      </button>
      {open && (
        <div id={id} className="detail-parts">
          {detailedSteps(browser, from, window.location.host).map((part) => (
            <DetailPart key={part.heading} part={part} level={level} />
          ))}
        </div>
      )}
    </div>
  )
}
