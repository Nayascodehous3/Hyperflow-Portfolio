import { Box, Heading, Text } from '@chakra-ui/react'
import { ArrowLeft } from 'lucide-react'
import { Link } from 'react-router-dom'
import type { features } from './navigation'

type Feature = (typeof features)[keyof typeof features]

export function FeaturePlaceholder({ feature, detail }: { feature: Feature; detail: string }) {
  const { label, description, icon: Icon } = feature

  return (
    <>
      <Link className="back-link" to="/">
        <ArrowLeft size={16} aria-hidden="true" /> Back to overview
      </Link>
      <Box as="header" className="page-heading">
        <Heading as="h1" tabIndex={-1}>{label}</Heading>
        <Text>{description}</Text>
      </Box>
      <Box as="section" className="empty-state">
        <span className="feature-icon"><Icon size={25} aria-hidden="true" /></span>
        <Heading as="h2">Coming soon</Heading>
        <Text>{detail}</Text>
      </Box>
    </>
  )
}
