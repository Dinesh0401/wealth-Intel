"""Planning aggregate and value objects. No framework or storage imports."""
from dataclasses import dataclass, replace
from decimal import Decimal, localcontext, ROUND_HALF_EVEN
from uuid import UUID, uuid4

class DomainError(ValueError): pass
class Conflict(Exception): pass
class NotFound(Exception): pass

@dataclass(frozen=True)
class Money:
    amount: Decimal
    currency: str = "INR"
    def __post_init__(self):
        if self.currency != "INR" or not isinstance(self.amount, Decimal) or not self.amount.is_finite() or self.amount < 0 or self.amount > Decimal("1000000000000"):
            raise DomainError("Invalid INR amount")
        if self.amount != self.amount.quantize(Decimal(".01")):
            raise DomainError("Money must use at most two decimal places")
        object.__setattr__(self, "amount", self.amount.quantize(Decimal(".01")))

@dataclass(frozen=True)
class Scenario:
    monthly: Money
    months: int
    annual_return: Decimal
    def __post_init__(self):
        if type(self.months) is not int or not 1 <= self.months <= 600:
            raise DomainError("Months must be 1 to 600")
        if not isinstance(self.annual_return,Decimal) or not self.annual_return.is_finite() or not Decimal("-.99") <= self.annual_return <= Decimal("1"):
            raise DomainError("Annual return must be between -0.99 and 1")
        if self.annual_return != self.annual_return.quantize(Decimal(".00000001")):
            raise DomainError("Return precision exceeds eight decimals")
    def projected(self):
        with localcontext() as ctx:
            ctx.prec=80
            rate=(Decimal(1)+self.annual_return)**(Decimal(1)/12)-1
            value=Decimal(0)
            for _ in range(self.months):value=value*(1+rate)+self.monthly.amount
            return value.quantize(Decimal(".01"),rounding=ROUND_HALF_EVEN)

@dataclass(frozen=True)
class Goal:
    id: UUID
    owner_id: UUID
    name: str
    target: Money
    scenario: Scenario
    version: int = 1
    def __post_init__(self):
        if not isinstance(self.id,UUID) or not isinstance(self.owner_id,UUID) or not isinstance(self.name,str) or not 1<=len(self.name.strip())<=80 or self.target.amount<=0 or type(self.version) is not int or self.version<1:
            raise DomainError("Invalid goal")
    @classmethod
    def create(cls,owner_id,name,target,scenario):
        return cls(uuid4(),owner_id,name.strip(),target,scenario)
    def revise(self,name,target,scenario,expected_version):
        if self.version!=expected_version:raise Conflict("Goal version conflict")
        return replace(self,name=name.strip(),target=target,scenario=scenario,version=self.version+1)
