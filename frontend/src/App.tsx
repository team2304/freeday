import { Navigate, Route, Routes } from 'react-router'
import RequireSession from './auth/RequireSession'
import Layout from './components/Layout'
import AuthPage from './pages/AuthPage'
import DashboardPage from './pages/DashboardPage'
import DocumentsPage from './pages/DocumentsPage'
import JobPage from './pages/JobPage'
import RulesPage from './pages/RulesPage'
import { NewShipmentPage, ShipmentPage } from './pages/ShipmentFormPage'
import ShipmentsPage from './pages/ShipmentsPage'

export default function App() {
  return (
    <Routes>
      <Route element={<RequireSession loggedIn={false} />}>
        <Route path="/login" element={<AuthPage key="login" mode="login" />} />
        <Route path="/register" element={<AuthPage key="register" mode="register" />} />
      </Route>
      <Route element={<RequireSession loggedIn />}>
        <Route element={<Layout />}>
          <Route path="/" element={<DashboardPage />} />
          <Route path="/shipments" element={<ShipmentsPage />} />
          <Route path="/shipments/new" element={<NewShipmentPage />} />
          <Route path="/shipments/:id" element={<ShipmentPage />} />
          <Route path="/rules" element={<RulesPage />} />
          <Route path="/documents" element={<DocumentsPage />} />
          <Route path="/jobs/:id" element={<JobPage />} />
        </Route>
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
