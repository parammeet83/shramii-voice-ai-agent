import type { Metadata } from "next"

import { DoNotCallBadge } from "@/components/badges"
import { PageHeader } from "@/components/page-header"
import { Card } from "@/components/ui/card"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { getCustomers } from "@/lib/api"
import { formatPhone, LANGUAGE_LABELS } from "@/lib/format"

export const metadata: Metadata = { title: "Customers" }

export default async function CustomersPage() {
  const customers = await getCustomers()
  return (
    <>
      <PageHeader
        title="Customers"
        description={`${customers.total} fictional customers. The phone numbers cannot be dialled.`}
      />
      <Card className="py-0">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="pl-4">Name</TableHead>
              <TableHead>Phone</TableHead>
              <TableHead>Language</TableHead>
              <TableHead className="pr-4">Address and landmark</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {customers.items.map((customer) => (
              <TableRow key={customer.id}>
                <TableCell className="pl-4 font-medium">{customer.full_name}</TableCell>
                <TableCell className="tabular-nums">
                  <p>{formatPhone(customer.phone_number)}</p>
                  {customer.do_not_phone && <DoNotCallBadge />}
                </TableCell>
                <TableCell>{LANGUAGE_LABELS[customer.preferred_language]}</TableCell>
                <TableCell className="min-w-72 py-3 pr-4 whitespace-normal">
                  <p>
                    {customer.address_line}, {customer.city} {customer.postal_code}
                  </p>
                  {customer.landmark && (
                    <p className="text-muted-foreground">{customer.landmark}</p>
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Card>
    </>
  )
}
