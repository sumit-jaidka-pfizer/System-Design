# Design Patterns Roadmap

Follow the core path in order or name a pattern to jump to it. Start with a checkout function, not an HTTP service. Every lesson below has a ready-to-run lab. Checkboxes track demonstrated learning, not whether the lesson is prepared. Use [PROGRESS.md](PROGRESS.md) to resume.

```mermaid
flowchart LR
    F[Find what changes] --> D[Connect dependencies]
    D --> B[Coordinate behavior]
    B --> C[Refactor the checkout]
```

## Level 0: Find What Changes

- [ ] **DP 0.1 Strategy**: Predict where a new shipping rule changes the code, and when a branch is simpler. [Lesson](00-Foundations/0.1-strategy-and-changing-rules.md) | [Lab](00-Foundations/labs/shipping_strategy.py)
- [ ] **DP 0.2 Objects, Contracts, and Composition**: Replace a collaborator in a checkout test without subclassing checkout. [Lesson](00-Foundations/0.2-objects-contracts-and-composition.md) | [Lab](00-Foundations/labs/checkout_composition.py)

## Level 1: Connect Dependencies

- [ ] **DP 1.1 Adapter**: Use two carrier quote formats without exposing carrier-specific fields to checkout. [Lesson](01-Connect-Dependencies/1.1-adapter.md) | [Lab](01-Connect-Dependencies/labs/carrier_adapter.py)
- [ ] **DP 1.2 Factory Method**: Compare a plain factory function with an overridable creation step in a reusable label workflow. [Lesson](01-Connect-Dependencies/1.2-factory-method.md) | [Lab](01-Connect-Dependencies/labs/label_factory_method.py)
- [ ] **DP 1.3 Decorator**: Count fee calls by wrapping a rule without changing how checkout uses it. [Lesson](01-Connect-Dependencies/1.3-decorator.md) | [Lab](01-Connect-Dependencies/labs/fee_decorator.py)
- [ ] **DP 1.4 Facade**: Give callers one checkout operation that coordinates pricing, inventory, and receipt recording. [Lesson](01-Connect-Dependencies/1.4-facade.md) | [Lab](01-Connect-Dependencies/labs/checkout_facade.py)

## Level 2: Coordinate Behavior

- [ ] **DP 2.1 State**: Compare a transition table with objects that handle each order state. [Lesson](02-Coordinate-Behavior/2.1-state.md) | [Lab](02-Coordinate-Behavior/labs/order_state.py)
- [ ] **DP 2.2 Observer**: Notify local listeners about a paid order and predict what happens when one listener fails. [Lesson](02-Coordinate-Behavior/2.2-observer.md) | [Lab](02-Coordinate-Behavior/labs/paid_order_observer.py)
- [ ] **DP 2.3 Command**: Package packing and receipt work so a worker can run it later. [Lesson](02-Coordinate-Behavior/2.3-command.md) | [Lab](02-Coordinate-Behavior/labs/packing_commands.py)
- [ ] **DP 2.4 Chain of Responsibility**: Pass an order through ordered checks and decide when to stop. [Lesson](02-Coordinate-Behavior/2.4-chain-of-responsibility.md) | [Lab](02-Coordinate-Behavior/labs/order_check_chain.py)

## Level 3: Refactor the Checkout

- [ ] **DP 3.1 Capstone**: Add a partner's shipping rule and an incompatible carrier without breaking old totals. Choose at most two patterns and defend one you left out. [Lesson](03-Checkout-Capstone/3.1-checkout-capstone.md) | [Lab](03-Checkout-Capstone/labs/checkout_capstone.py)

## Optional Classic Patterns

The core plus these branches cover all 23 classic Gang of Four patterns. Come back by name when a problem calls for one; none of these branches gates the capstone.

### Level 4: Creational Patterns

- [ ] **DP 4.1 Abstract Factory**: Create a compatible label and tracking pair from a chosen carrier family. [Lesson](04-Optional-Creational/4.1-abstract-factory.md) | [Lab](04-Optional-Creational/labs/carrier_family_factory.py)
- [ ] **DP 4.2 Builder**: Assemble a shipment in stages and keep finished shipments separate from the draft. [Lesson](04-Optional-Creational/4.2-builder.md) | [Lab](04-Optional-Creational/labs/shipment_builder.py)
- [ ] **DP 4.3 Prototype**: Clone a configured packing template and decide which data must be independent. [Lesson](04-Optional-Creational/4.3-prototype.md) | [Lab](04-Optional-Creational/labs/packing_prototype.py)
- [ ] **DP 4.4 Singleton**: Compare globally enforced access with sharing one explicitly chosen counter. [Lesson](04-Optional-Creational/4.4-singleton.md) | [Lab](04-Optional-Creational/labs/order_singleton.py)

### Level 5: Structural Patterns

- [ ] **DP 5.1 Bridge**: Let document kinds and their output formats change independently. [Lesson](05-Optional-Structural/5.1-bridge.md) | [Lab](05-Optional-Structural/labs/document_bridge.py)
- [ ] **DP 5.2 Composite**: Price a single item or a box of nested bundles through the same operation. [Lesson](05-Optional-Structural/5.2-composite.md) | [Lab](05-Optional-Structural/labs/bundle_composite.py)
- [ ] **DP 5.3 Flyweight**: Share fixed product records without mixing up order quantities. [Lesson](05-Optional-Structural/5.3-flyweight.md) | [Lab](05-Optional-Structural/labs/catalog_flyweight.py)
- [ ] **DP 5.4 Proxy**: Use a stand-in to save carrier calls and observe what happens when the original rate changes. [Lesson](05-Optional-Structural/5.4-proxy.md) | [Lab](05-Optional-Structural/labs/quote_proxy.py)

### Level 6: Behavioral Patterns

- [ ] **DP 6.1 Iterator**: Ask for the next order without knowing how order IDs are divided into pages. [Lesson](06-Optional-Behavioral/6.1-iterator.md) | [Lab](06-Optional-Behavioral/labs/order_iterator.py)
- [ ] **DP 6.2 Template Method**: Vary a step in the packing process without changing its required sequence. [Lesson](06-Optional-Behavioral/6.2-template-method.md) | [Lab](06-Optional-Behavioral/labs/packing_template_method.py)
- [ ] **DP 6.3 Mediator**: Coordinate payment and stock confirmations arriving in either order. [Lesson](06-Optional-Behavioral/6.3-mediator.md) | [Lab](06-Optional-Behavioral/labs/fulfillment_mediator.py)
- [ ] **DP 6.4 Memento**: Save, change, and restore an order draft without sharing its editable data. [Lesson](06-Optional-Behavioral/6.4-memento.md) | [Lab](06-Optional-Behavioral/labs/draft_memento.py)
- [ ] **DP 6.5 Visitor**: Write new reports over a stable set of item types and explain the cost of adding a type. [Lesson](06-Optional-Behavioral/6.5-visitor.md) | [Lab](06-Optional-Behavioral/labs/order_report_visitor.py)
- [ ] **DP 6.6 Interpreter**: Evaluate a promotion using a tree of small rules with explicit grouping. [Lesson](06-Optional-Behavioral/6.6-interpreter.md) | [Lab](06-Optional-Behavioral/labs/promotion_interpreter.py)