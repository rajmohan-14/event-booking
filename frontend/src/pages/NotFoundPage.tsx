import { Link } from 'react-router'
import { buttonClass } from '../components/buttonClass'
import { PageMessage } from '../components/PageMessage'

export function NotFoundPage() {
  return (
    <PageMessage
      title="There's nothing at this address"
      action={
        <Link to="/events" className={buttonClass('primary')}>
          Go to upcoming events
        </Link>
      }
    >
      The link may be old or mistyped.
    </PageMessage>
  )
}
