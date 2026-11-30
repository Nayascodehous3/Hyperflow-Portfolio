import { Box, Heading, Text } from '@chakra-ui/react'
import { ArrowUpRight } from 'lucide-react'
import { Link } from 'react-router-dom'
import { features } from '@/components/navigation'

export function OverviewPage() {
  return (
    <>
      <Box as="header" className="page-heading overview-heading">
        <Heading as="h1" tabIndex={-1}>Overview</Heading>
        <Text>Explore the HyperFlow workspace for machine learning development.</Text>
      </Box>
      <section aria-labelledby="feature-heading">
        <Heading as="h2" id="feature-heading" className="section-heading">Features</Heading>
        <ul className="feature-grid">
          {Object.values(features).map(({ path, label, description, icon: Icon }) => (
            <li key={path}>
              <Link className="feature-card" to={path}>
                <span className="feature-icon"><Icon size={23} aria-hidden="true" /></span>
                <ArrowUpRight className="card-arrow" size={19} aria-hidden="true" />
                <Heading as="h3">{label}</Heading>
                <Text>{description}</Text>
              </Link>
            </li>
          ))}
        </ul>
      </section>
    </>
  )
}
