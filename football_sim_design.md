# Football simulation design

A Football Manager style engine for American football. This is a design, not built code. All diagrams use [Mermaid](https://mermaid.js.org), which GitHub draws automatically.

## Contents

**Match engine**
1. [Game layer](#1-game-layer)
2. [Live play](#2-live-play)
3. [Player view](#3-player-view)
4. [Brains and actions](#4-brains-and-actions)
5. [Assignments](#5-assignments)
6. [Player tendencies](#6-player-tendencies)
7. [Weapons](#7-weapons)

**Coach AI**

8. [Coach classes](#8-coach-classes)
9. [How a coach calls a play](#9-how-a-coach-calls-a-play)

**Behavior**

10. [Passing play](#10-passing-play)
11. [One down](#11-one-down)
12. [The ball](#12-the-ball)
13. [Quarterback decision](#13-quarterback-decision)
14. [Play action](#14-play-action)
15. [Zone defender](#15-zone-defender)
16. [Field goal](#16-field-goal)

**Management**

17. [Management overview](#17-management-overview)
18. [General managers and owners](#18-general-managers-and-owners)
19. [Draft classes](#19-draft-classes)
20. [On the clock in the draft](#20-on-the-clock-in-the-draft)
21. [Morale and bonds](#21-morale-and-bonds)
22. [Contract talks](#22-contract-talks)
23. [Injuries and practice](#23-injuries-and-practice)
24. [The year](#24-the-year)
25. [One week](#25-one-week)
26. [Free agency and holdouts](#26-free-agency-and-holdouts)
27. [Player development](#27-player-development)

**Defensive tricks**

28. [Stunts and disguises](#28-stunts-and-disguises)

**One-on-one contests**

29. [Catching a pass](#29-catching-a-pass)
30. [Making a tackle](#30-making-a-tackle)
31. [Pass block against pass rush](#31-pass-block-against-pass-rush)
32. [Run blocking](#32-run-blocking)
33. [Receiver against press coverage](#33-receiver-against-press-coverage)

**Coaches and your career**

34. [Coaching staff and career](#34-coaching-staff-and-career)
35. [A losing season](#35-a-losing-season)

**Roster rules**

36. [Roster and waivers](#36-roster-and-waivers)
37. [Cut day](#37-cut-day)

**Team budget**

38. [Budget and stadium](#38-budget-and-stadium)

**Media and fans**

39. [Press and fan mood](#39-press-and-fan-mood)

**League history**

40. [Records, awards and legacy](#40-records-awards-and-legacy)

## Design rules

1. **Brains read, the simulator writes.** A `Brain` reads a `PlayerView` and returns an `Action`. Only `PlaySimulator` and its resolvers change `PlayState`.
2. **Views can be wrong, resolvers cannot.** `PlayerView` is what a player thinks is true. Resolvers always use the real `PlayState`.
3. **`EventLog` is the only thing that leaves a play.** `RulesEngine` turns it into the next `GameState`, and `Viewer` replays it. No graphics code in the engine.
4. **Resolvers use `effective_ratings`, never base `ratings`.** Fatigue and morale are already included.
5. **Ratings say how well, tendencies say what he prefers.** A tendency never changes how well a player performs.
6. **Big plays come from the simulation.** No "breakaway" or "blitz success" rolls.
7. **Weapons bend a rule, never decide a result.** Only `WeaponRules` applies them. Two Weapons cancel only when they change the same number in the same contest.
8. **No cheating.** Coaches see predictions, not the other side's call. Teams see scout reports, not true ratings. Puppet Master is the one deliberate exception.
9. **One random generator, passed down from `GameSimulator`.** The same seed replays the same game.
10. **Morale changes effort and focus, never talent.** Its effect on the field is capped at about 3% either way, and it drifts back to normal.
11. **Never reward injuring someone.** No tactic or Weapon raises injury chances on purpose.
12. **Weeks run in a fixed order, and no team acts on a decision another team has not announced.**
13. **Money stays easy to read.** Player money is the salary cap. Everything else is one yearly budget in stars. No ticket or merchandise prices, sponsors, debt or ticket sales. Every money decision gets one plain sentence.

---

# Match engine

## 1. Game layer

Everything outside a single play.

```mermaid
classDiagram
  direction TB
  class GameSimulator {
    -rng: Random
    +play_game() GameState
    +run_down()
  }
  class Team {
    +roster: List~Player~
    +depth_chart: DepthChart
  }
  class Player {
    +position: Position
    +ratings: Ratings
    +tendencies: PlayerTendencies
    +weapon: Weapon or None
    +morale: Morale
    +body: Body
  }
  class Body {
    +height: float
    +weight: float
    +arm_length: float
  }
  class Ratings {
    +speed, strength, agility
    +awareness, stamina, durability
    +position skills
  }
  class GameState {
    +down, distance, ball_on
    +score, possession
    +timeouts: Map
    +matchup_memory: MatchupMemory
  }
  class PlayerCondition {
    +player: Player
    +energy: float
    +condition: float
    +health: float
    +injuries: List~Injury~
  }
  class FatigueModel {
    +drain(agent, dt)
    +recover(seconds)
    +effective(ratings, condition, morale)
  }
  class GameClock {
    +game_clock: float
    +play_clock: float
    +running: bool
  }
  class CoachAI {
    see diagram 8
  }
  class PlayCall {
    <<abstract>>
    +formation: Formation
    +assignments: Map
  }
  class PreSnapSimulator {
    +adjustments_left: int
    +run(offense, defense)
  }
  class PlaySimulator {
    +simulate(offense, defense)
  }
  class EventLog {
    +events, frames, touches
    +qb_views: List~PlayerView~
    +possession_changes: List
    +fouls: List~Foul~
    +pressure_credit: List
    +weapon_events: List
    +end_reason, end_time
  }
  class RulesEngine {
    +resolve(state, log) GameState
  }
  class Ruleset {
    +kick_rules
    +clock_rules
    +penalty_table
    +injured_list_rules
  }
  class Viewer {
    +replay(log)
    +replay_qb_eyes(log)
  }
  GameSimulator "1" *-- "1" GameState
  GameSimulator "1" o-- "2" Team
  GameSimulator "1" o-- "2" CoachAI
  GameSimulator --> FatigueModel : recover between plays
  GameSimulator --> PreSnapSimulator
  GameSimulator --> PlaySimulator
  GameSimulator --> RulesEngine
  GameState "1" *-- "1" GameClock
  GameState "1" *-- "many" PlayerCondition
  FatigueModel ..> PlayerCondition : updates
  Team "1" *-- "many" Player
  Player "1" *-- "1" Ratings
  Player "1" *-- "1" Body
  CoachAI ..> PlayCall : creates
  PreSnapSimulator ..> PlayCall : may change
  PreSnapSimulator ..> EventLog : starts
  PlaySimulator ..> EventLog : fills
  RulesEngine --> Ruleset
  RulesEngine ..> EventLog : reads
  Viewer ..> EventLog : reads
```

## 2. Live play

From snap to whistle, in 0.1-second steps.

```mermaid
classDiagram
  direction LR
  class PlaySimulator {
    -dt: float = 0.1
    -step()
    -apply(action, agent)
    -add_cue(kind, real)
  }
  class ViewBuilder {
    +build(agent, state) PlayerView
  }
  class PlayState {
    +time: float
    +phase: PlayPhase
    +carrier: PlayerAgent
    +possession: Team
    +clock_plan: ClockPlan
    +is_dead() bool
  }
  class PlayerAgent {
    +player: Player
    +condition: PlayerCondition
    +effective_ratings: Ratings
    +position, velocity, facing
    +reaction_timer: float
    +noticed: Map~Cue, time~
    +locked_until: CueKind
    +disabled_until: float
    +disabled_reason: DisabledReason
    +rush_pressure: float
    +broken_tackles: int
    +weapon_uses: int
    +revealed_to: Set
  }
  class DisabledReason {
    <<enumeration>>
    DOWN
    FROZEN
    OFF_BALANCE
  }
  class Ball {
    +position: Vec2
    +height: float
    +velocity: Vec2
    +status: BallStatus
    +tipped: bool
    +secured_at: float or None
  }
  class BallStatus {
    <<enumeration>>
    HELD
    IN_AIR
    LOOSE
    DEAD
  }
  class Cue {
    +kind: CueKind
    +time: float
    +position: Vec2
    +real: bool
  }
  class CueKind {
    <<enumeration>>
    SNAP
    BLITZ
    SAFETY_ROTATION
    QB_EYES
    HANDOFF
    ROUTE_BREAK
    BALL_THROWN
    SCRAMBLE
    POSSESSION_CHANGED
    KICK_LANDED
    KICK_TOUCHED
  }
  class BlockEngagement {
    +blockers: List~PlayerAgent~
    +rushers: List~PlayerAgent~
    +leverage: float
    +side: inside or outside
    +push: Vec2
    +sealed: bool
    +started_at: float
  }
  class TackleEngagement {
    +carrier: PlayerAgent
    +tacklers: List~PlayerAgent~
    +grip: float
    +forward_progress: Vec2
  }
  class Foul {
    +kind, player, spot, time
    +before_turnover: bool
    +called: bool
  }
  class WeaponRules {
    +modify(agent, hook, value, state)
  }
  class Resolver {
    <<interface>>
    +resolve(state, dt)
  }
  class MovementModel {
    +arrival_time(agent, point)
  }
  class BlockModel {
    +update_leverage(engagement)
    +exchange(blockers, rushers)
    +update_rush_pressure(qb)
    +knock_down(agent, chain_limit)
  }
  class PassModel {
    +launch(action, qb, ball)
    +check_batted(ball)
    +deflect(ball)
    +path_crosses(ball, agent) bool
    +resolve_catch(candidates)
    -reach_chance(agent, action)
    -hands_chance(agent, action)
    -hold_chance(agent, hit)
    -feet_in_bounds(agent) bool
  }
  class TackleModel {
    +in_position(tackler, carrier) bool
    +solid_contact(tackler, carrier) bool
    +update_grip(engagement)
    +momentum(agent) float
    +resolve_evade(a, b, kind)
    +fumble_chance(a, b)
  }
  class KickModel {
    +launch(action, ball)
    +bounce(ball)
    +catch_or_muff(agent)
    +check_uprights(ball) bool
  }
  class LooseBallModel {
    +resolve_recovery(players)
  }
  class FoulModel {
    +check_fouls(state)
  }
  class FatigueModel {
    +drain(agent, dt)
    +recover(seconds)
    +effective(ratings, condition, morale)
  }
  class InjuryModel {
    +check_injury(hit, agent)
  }
  PlaySimulator "1" *-- "1" PlayState
  PlaySimulator --> ViewBuilder
  ViewBuilder ..> PlayState : reads
  PlaySimulator "1" o-- "9" Resolver
  PlayState "1" *-- "22" PlayerAgent
  PlayState "1" *-- "1" Ball
  PlayState "1" *-- "many" Cue
  PlayState "1" *-- "many" BlockEngagement
  PlayState "1" *-- "0..1" TackleEngagement
  PlayerAgent --> DisabledReason
  Ball --> BallStatus
  Cue --> CueKind
  Resolver --> WeaponRules : asks
  Resolver <|.. MovementModel
  Resolver <|.. BlockModel
  Resolver <|.. PassModel
  Resolver <|.. TackleModel
  Resolver <|.. KickModel
  Resolver <|.. LooseBallModel
  Resolver <|.. FoulModel
  Resolver <|.. FatigueModel
  Resolver <|.. InjuryModel
  FoulModel ..> Foul : creates
```

## 3. Player view

What is true, and what each player thinks is true.

```mermaid
classDiagram
  direction TB
  class PlaySimulator {
    -step()
    -apply(action, agent)
  }
  class PlayState {
    the truth
    +agents, ball, cues
    +engagements, possession
  }
  class ViewBuilder {
    +build(agent, state) PlayerView
  }
  class PlayerView {
    what he thinks is true
    +visible_agents: List
    +noticed_cues: List
    +ball_position: Vec2
    +rush_pressure: float
    +situation: down, distance and clock
    +known_call: OffensiveCall or None
    +apparent_openness(receiver) float
  }
  class WeaponRules {
    +modify(agent, hook, value, state)
  }
  class Brain {
    <<abstract>>
    +decide(agent, view) Action
  }
  class Action {
    <<abstract>>
  }
  class Resolver {
    <<interface>>
    +resolve(state, dt)
  }
  PlaySimulator "1" *-- "1" PlayState
  PlaySimulator --> ViewBuilder
  ViewBuilder ..> PlayState : reads the truth
  ViewBuilder --> WeaponRules : asks what is hidden
  ViewBuilder ..> PlayerView : creates
  Brain ..> PlayerView : reads only this
  Brain ..> Action : returns
  PlaySimulator ..> Action : applies
  PlaySimulator "1" o-- "9" Resolver
  Resolver ..> PlayState : uses the truth
```

## 4. Brains and actions

What a player decides right now.

```mermaid
classDiagram
  direction LR
  class PlayerView {
    see diagram 3
  }
  class PlayerTendencies {
    see diagram 6
  }
  class PreSnapSimulator {
    +adjustments_left: int
    +run(offense, defense)
  }
  class Brain {
    <<abstract>>
    +decide(agent, view) Action
    +notice_delay(agent, cue) float
    +believes_cue(agent, cue) bool
    +expect(opponent, memory) Map
  }
  class MatchupMemory {
    +habits: Map
    +record(play_result)
  }
  class QBBrain {
    +read_defense(view)
    -score_read(receiver, view) float
    -choose_look_off(view) PlayerAgent
  }
  class CarrierBrain {
    -score_lane(direction, view) float
    -protect_ball(view) bool
  }
  class ReturnerBrain {
    -choose_return(view)
  }
  class AssignmentBrain
  class Action {
    <<abstract>>
  }
  class MoveAction {
    +target_point, speed
  }
  class LookOffAction {
    +look_at: Vec2
    +defender
  }
  class ThrowAction {
    +target_point, receiver
    +velocity: float
    +arc: lob, touch or bullet
  }
  class ThrowAwayAction
  class AudibleAction {
    +new_call: OffensiveCall
    +is_fake: bool
  }
  class DefensiveAdjustAction {
    +changes: Map
  }
  class RushMoveAction {
    +move: speed, bull, inside, spin or swim
  }
  class PassSetAction {
    +depth: deep, balanced or short
  }
  class ClimbAction {
    +next_defender
  }
  class ReleaseAction {
    +move: outside, inside or hesitate
  }
  class PressAction {
    +technique: jam, mirror or bail
  }
  class ScrambleAction {
    +escape_point: Vec2
  }
  class HandoffAction {
    +to_player
  }
  class FakeHandoffAction {
    +to_player
  }
  class EvadeAction {
    +kind, defender
  }
  class CatchAction {
    +style: hands, body, high point or dive
    +secure_first: bool
  }
  class CoverBallAction
  class GoDownAction
  class TackleAction {
    +kind: wrap, hit or strip
    +approach: controlled or full speed
    +carrier
  }
  class KickAction {
    +kind, power
    +direction, hang_time
  }
  class FairCatchAction
  Brain ..> PlayerView : reads only this
  Brain ..> PlayerTendencies : weighs options
  Brain ..> MatchupMemory : remembers this opponent
  Brain ..> Action : returns
  PreSnapSimulator ..> AudibleAction : applies
  PreSnapSimulator ..> DefensiveAdjustAction : applies
  Brain <|-- QBBrain
  Brain <|-- CarrierBrain
  Brain <|-- ReturnerBrain
  Brain <|-- AssignmentBrain
  Action <|-- MoveAction
  Action <|-- LookOffAction
  Action <|-- ThrowAction
  Action <|-- ThrowAwayAction
  Action <|-- AudibleAction
  Action <|-- DefensiveAdjustAction
  Action <|-- RushMoveAction
  Action <|-- PassSetAction
  Action <|-- ClimbAction
  Action <|-- ReleaseAction
  Action <|-- PressAction
  Action <|-- ScrambleAction
  Action <|-- HandoffAction
  Action <|-- FakeHandoffAction
  Action <|-- EvadeAction
  Action <|-- CatchAction
  Action <|-- CoverBallAction
  Action <|-- GoDownAction
  Action <|-- TackleAction
  Action <|-- KickAction
  Action <|-- FairCatchAction
```

## 5. Assignments

What a player was told to do.

```mermaid
classDiagram
  direction LR
  class PlayerAgent
  class Assignment {
    <<abstract>>
    +target(agent, view) Vec2
  }
  class Dropback {
    +drop_steps: int
    +reads: List~Read~
    +hot_read: Read
  }
  class Read {
    +receiver
    +ready_time: float
  }
  class Route {
    +points: List~RoutePoint~
    +look_back_point: Vec2
    +hot_route: Route
    +time_behind: float
  }
  class RoutePoint {
    +position: Vec2
    +speed: float
    +is_fake: bool
  }
  class Motion {
    +path: List~Vec2~
    +snap_point: Vec2
  }
  class RunPath {
    +aiming_point: Vec2
    +gap_reads
  }
  class ScrambleDrill
  class Block {
    +block_target: PlayerAgent
    +protect_spot: Vec2
    +kind: pass set, drive, reach, combo, pull or cut
    +climb_target: PlayerAgent or None
    +release_time: float
  }
  class PassRush {
    +gap: Gap
    +delay: float
    +stunt: Stunt or None
  }
  class RunFit
  class Spy {
    +spy_target: PlayerAgent
    +depth: float
  }
  class Coverage {
    <<abstract>>
  }
  class ManCoverage {
    +receiver
    +cushion: float
    +press: bool
    +rush_if_free: bool
  }
  class ZoneCoverage {
    +landmark: Vec2
    +threat: PlayerAgent
    +pass_off(teammate) bool
  }
  class Pursuit {
    +intercept_point: Vec2
  }
  class CoverLane {
    +lane
    +contain: bool
  }
  PlayerAgent --> "1" Assignment
  Assignment <|-- Dropback
  Assignment <|-- Route
  Assignment <|-- Motion
  Assignment <|-- RunPath
  Assignment <|-- ScrambleDrill
  Assignment <|-- Block
  Assignment <|-- PassRush
  Assignment <|-- RunFit
  Assignment <|-- Spy
  Assignment <|-- Coverage
  Assignment <|-- Pursuit
  Assignment <|-- CoverLane
  Dropback "1" *-- "many" Read
  Route "1" *-- "many" RoutePoint
  Coverage <|-- ManCoverage
  Coverage <|-- ZoneCoverage
```

## 6. Player tendencies

Each runs 0 to 100, and 50 has no effect. Every tendency should have an upside and a cost.

```mermaid
classDiagram
  direction LR
  class Player {
    +ratings: Ratings
    +tendencies: PlayerTendencies
  }
  class Brain {
    <<abstract>>
    +decide(agent, view) Action
  }
  class PlayerTendencies {
    <<abstract>>
    +weight(option) float
    +drift(coach)
  }
  class QBTendencies {
    +risk_tolerance: int
    +scramble_urge: int
    +run_first: int
    +hold_ball: int
    +first_read_lock: int
  }
  class RunningBackTendencies {
    +wait_for_blocks: int
    +bounce_outside: int
    +seek_contact: int
  }
  class ReceiverTendencies {
    +improvise: int
    +yards_after_catch: int
    +block_effort: int
  }
  class OffensiveLineTendencies {
    +aggression: int
    +hold_when_beaten: int
  }
  class DefensiveLineTendencies {
    +speed_over_power: int
    +chase_sacks: int
  }
  class LinebackerTendencies {
    +trust_first_read: int
    +blitz_timing: int
  }
  class DefensiveBackTendencies {
    +gamble: int
    +big_hitter: int
  }
  Player "1" *-- "0..1" PlayerTendencies
  Brain ..> PlayerTendencies : weighs options
  PlayerTendencies <|-- QBTendencies
  PlayerTendencies <|-- RunningBackTendencies
  PlayerTendencies <|-- ReceiverTendencies
  PlayerTendencies <|-- OffensiveLineTendencies
  PlayerTendencies <|-- DefensiveLineTendencies
  PlayerTendencies <|-- LinebackerTendencies
  PlayerTendencies <|-- DefensiveBackTendencies
```

## 7. Weapons

Always on. About one per team across the league, and some teams have none.

```mermaid
classDiagram
  direction TB
  class Player {
    +weapon: Weapon or None
  }
  class Weapon {
    +name: str
    +positions: List
    +rarity: Rarity
    +condition: optional
    +uses_per_play: optional
    +effects: List~WeaponEffect~
  }
  class WeaponEffect {
    +target: self or opponent
    +what_changes: Hook
    +amount: float
  }
  class WeaponRules {
    +modify(agent, hook, value, state) float
    -cancels(weapon_a, weapon_b, hook) bool
  }
  class WeaponCatalog {
    +load(file)
    +get(name) Weapon
  }
  class ViewBuilder
  class Brain {
    <<abstract>>
  }
  class Resolver {
    <<interface>>
  }
  class PreSnapSimulator
  class CoachAI {
    +plan_for_weapons(roster, opponent)
  }
  class EventLog {
    +weapon_events: List
  }
  Player "1" o-- "0..1" Weapon
  Weapon "1" *-- "many" WeaponEffect
  WeaponCatalog "1" *-- "22" Weapon
  WeaponRules ..> Weapon : reads
  ViewBuilder --> WeaponRules : asks
  Brain --> WeaponRules : asks
  Resolver --> WeaponRules : asks
  PreSnapSimulator --> WeaponRules : asks
  CoachAI ..> Weapon : plans around
  WeaponRules ..> EventLog : records use
```

### Offense

| Weapon | Position | Tier | What it does | How to beat it |
|---|---|---|---|---|
| Bullet Time | QB | Legendary | Notices everything instantly and rethinks every step | Cover everyone |
| Houdini | QB | Epic | The first defender to reach him almost always misses | Send a second man, or a spy |
| Cannon | QB | Rare | Throws 70 yards on the move with no accuracy loss | Pressure him early |
| Ice Veins | QB | Rare | Pressure has no effect in the last two minutes | Build a lead |
| Freight Train | RB | Epic | Harder to tackle with each broken tackle in a run | Hit him at the line |
| Ankle Breaker | RB | Rare | A successful juke also freezes the next defender | Gang tackle |
| Ghost | WR | Legendary | Zone defenders register him about a second late | Play man |
| Moon Boots | WR | Epic | Wins jump balls even in double coverage | Pressure the throw |
| Jet Fuel | WR | Rare | A second burst of speed after 20 yards | Deep safety help |
| Domino | OL | Legendary | A flattened defender takes down one more behind him | Spread the front |
| Brick Wall | OL | Rare | Cannot be beaten one-on-one for three seconds | Double him, or run a stunt |

### Defense

| Weapon | Position | Tier | What it does | How to beat it |
|---|---|---|---|---|
| Game Wrecker | DL | Epic | Beats a single block almost instantly | Double-team him |
| Black Hole | DT | Rare | Takes two blockers and will not be moved | Run outside |
| No Fly Zone | DL | Rare | Bats down passes thrown over him | Roll out, or throw with touch |
| Missile | LB | Epic | Hits top speed almost instantly on a blitz | Quick throws and screens |
| Mind Reader | LB | Rare | Never bites on fakes, moves before the handoff | Beat him with speed |
| Puppet Master | S or LB | Legendary | Knows the first play call, gets one adjustment | Late or fake audible |
| Phantom | CB | Legendary | Quarterbacks cannot see him | Motion before the snap |
| Ball Magnet | CB | Epic | Intercepts nearly any pass within reach | Double moves |
| Eraser | CB | Rare | His receiver struggles to separate | Throw elsewhere |
| Heat Seeker | S | Rare | Covers huge ground once the ball is thrown | Look him off |
| Thunderstrike | S or LB | Rare | Big hits cause far more fumbles | Go down early |

---

# Coach AI

## 8. Coach classes

`Coach` is a person who lasts for years. `CoachAI` runs one game, thinking as that coach.

```mermaid
classDiagram
  direction TB
  class Coach {
    +name: str
    +role: StaffRole
  }
  class CoachSkill {
    +play_calling: int
    +clock_skill: int
    +adaptability: int
    +player_development: int
  }
  class CoachPhilosophy {
    +run_pass_balance: float
    +blitz_rate: float
    +favorite_concepts: List
  }
  class CoachPersonality {
    +aggression: int
    +composure: int
    +stubbornness: int
    +creativity: int
    +trust: int
  }
  class CoachAI {
    +job_pressure: float
    +read_situation(state) Situation
    +choose_personnel(situation)
    +call_play(situation) PlayCall
    +choose_penalty(options)
    +use_timeout(state) bool
    +plan_for_weapons(roster, opponent)
  }
  class GamePlan {
    +run_pass_balance: float
    +favorite_concepts: List
    +blitz_rate: float
  }
  class Playbook {
    +filter(situation) List
  }
  class Situation {
    +down, distance, ball_on
    +must_have: Score
    +four_down: bool
    +clock_plan: ClockPlan
  }
  class OpponentModel {
    +observed_habits: Map
    +predict(situation) Map
    +update(log)
  }
  class PlayEvaluator {
    +score(call, situation, prediction) float
    -adjust_for_matchups(odds)
    -adjust_for_weapons(odds)
    -skill_error(skill) float
    -personality_push(call, personality, job_pressure) float
  }
  class MatchupTable {
    +outcome_odds(concept, coverage)
  }
  class WinModel {
    +win_chance(state) float
  }
  class PlayCall {
    <<abstract>>
    +formation, assignments
  }
  class OffensiveCall {
    +concept: Concept
    +protection: Protection
    +run_scheme: RunScheme
    +alternates: List
    +snap_count: int
    +is_fake: bool
  }
  class Protection {
    +slide_direction
    +man_blocks: Map
    +back_reads: List
    +assign(rushers)
  }
  class RunScheme {
    +kind: zone, power or counter
    +track: Vec2
    +assign(front)
  }
  class DefensiveCall {
    +front, coverage
    +blitzers: List
    +stunts: List~Stunt~
    +disguise: Disguise or None
  }
  Coach "1" *-- "1" CoachSkill
  Coach "1" *-- "1" CoachPhilosophy
  Coach "1" *-- "1" CoachPersonality
  CoachAI --> "1" Coach : thinks as
  CoachAI "1" o-- "1" GamePlan
  CoachAI "1" o-- "1" Playbook
  CoachAI "1" *-- "1" OpponentModel
  CoachAI --> PlayEvaluator
  CoachAI ..> Situation : creates
  CoachAI ..> PlayCall : returns
  PlayEvaluator --> MatchupTable
  PlayEvaluator --> WinModel
  PlayCall <|-- OffensiveCall
  PlayCall <|-- DefensiveCall
  OffensiveCall "1" *-- "0..1" Protection
  OffensiveCall "1" *-- "0..1" RunScheme
```

## 9. How a coach calls a play

Both coaches run this separately, without seeing each other's call.

```mermaid
flowchart TB
  S((Play ends)) --> TO{"Worth a timeout?"}
  TO -- yes --> U["Use timeout"]
  TO -- no --> A["1. Read situation"]
  U --> A
  A --> F{"Offense on fourth down?"}
  F -- yes --> C["Compare go, kick and punt by win chance"]
  C -- "kick or punt" --> SP["Special teams call"]
  C -- go --> P["2. Choose personnel"]
  F -- no --> P
  P --> L["3. Shortlist calls from Playbook"]
  L --> O["Predict opponent with OpponentModel"]
  O --> E["4. Score each call by win chance"]
  E --> N["Add skill error and personality push"]
  N --> K["5. Pick, usually the best"]
  K --> R["Pre-snap and live play"]
  SP --> R
  R --> M["Update OpponentModel from EventLog"]
  M --> G{"Game over?"}
  G -- no --> S
  G -- yes --> X((End))
```

---

# Behavior

## 10. Passing play

```mermaid
sequenceDiagram
  participant Sim as PlaySimulator
  participant St as PlayState
  participant VB as ViewBuilder
  participant QB as QBBrain
  participant RC as Receiver and corner brains
  participant PM as PassModel
  Sim->>St: add cue SNAP
  loop every 0.1 s until the throw
    Sim->>VB: build(agent, state) for each player
    VB-->>Sim: PlayerViews
    Sim->>RC: decide(agent, view)
    RC-->>Sim: MoveActions
    Sim->>QB: decide(agent, view)
    QB-->>Sim: drop, look off or hold
    Sim->>St: apply actions, then run resolvers
    opt receiver reaches a break
      Sim->>St: add cue ROUTE_BREAK, real or fake
      Note over RC: corner notices after his own delay
    end
  end
  Sim->>QB: decide(agent, view)
  QB-->>Sim: ThrowAction
  Sim->>PM: launch(action, qb, ball)
  PM->>St: ball IN_AIR
  Sim->>St: add cue BALL_THROWN
  loop every 0.1 s until arrival
    Sim->>RC: decide(agent, view)
    RC-->>Sim: play the ball once noticed
    Sim->>St: apply actions, then run resolvers
    Sim->>PM: check_batted(ball)
    Sim->>PM: path_crosses(ball, agent)
  end
  Sim->>RC: decide(agent, view)
  RC-->>Sim: CatchAction
  Sim->>PM: resolve_catch(candidates)
  Note over PM: reach, hands, contact, feet, see diagram 29
  alt secured
    PM->>St: catcher is the carrier
    Sim->>St: give him CarrierBrain
  else not caught
    PM->>St: ball DEAD
  end
```

## 11. One down

```mermaid
stateDiagram-v2
  direction TB
  state "Play call" as Call
  state "Pre-snap" as Pre
  state "Live play" as Live
  state "Dead ball" as Dead
  state "Penalty decision" as Pen
  state "Apply rules" as Rules
  state "Clock and coach" as Clock
  [*] --> Call
  Call --> Pre : both teams line up
  Pre --> Pre : audible, shift, motion or adjustment
  Pre --> Clock : timeout called
  Pre --> Pen : foul kills the play
  Pre --> Live : SNAP
  Live --> Dead : tackle, incomplete, score, out of bounds
  Dead --> Pen : flag thrown
  Dead --> Rules : no flag
  Pen --> Rules : accept, decline or offset
  Rules --> Clock : GameState updated
  Clock --> Call : next down
  Clock --> [*] : game over
```

## 12. The ball

```mermaid
stateDiagram-v2
  direction TB
  state "HELD" as Held
  state "IN_AIR" as Air
  state "LOOSE" as Loose
  state "DEAD" as Dead
  [*] --> Held : snap received
  Held --> Held : handoff
  Held --> Air : pass or kick
  Air --> Air : tipped pass, new path
  Air --> Held : catch or interception secured
  Air --> Loose : muff, blocked kick, kick bounces
  Air --> Dead : incomplete pass
  Held --> Loose : fumble
  Loose --> Held : recovered and advanced
  Loose --> Dead : downed or out of bounds
  Held --> Dead : tackled, scored, out of bounds
  Dead --> [*]
```

## 13. Quarterback decision

What `QBBrain.decide()` does. Tendencies and `rush_pressure` change the scores.

```mermaid
flowchart TB
  S((Start)) --> A{"Timer expired or free rusher noticed?"}
  A -- no --> K["Continue last action"]
  A -- yes --> P{"Under pressure?"}
  P -- no --> R["Score reads that are ready"]
  R --> G{"Best read good enough?"}
  G -- yes --> T["ThrowAction"]
  G -- no --> W["Hold or look off, move to next read"]
  P -- yes --> H["Score every option: throw, scramble, evade, run, throw away"]
  H --> B{"Highest score?"}
  B -- "open receiver" --> T
  B -- "open space" --> C["ScrambleAction"]
  B -- "defender in reach" --> E["EvadeAction"]
  B -- "clear lane" --> N["Swap to CarrierBrain, one-way"]
  B -- "nothing" --> X["ThrowAwayAction"]
  C --> Z["Reset timer, rethink next time"]
  E --> Z
  W --> Z
```

## 14. Play action

Double moves and look-offs work the same way: a cue with `real = false`.

```mermaid
sequenceDiagram
  participant Sim as PlaySimulator
  participant St as PlayState
  participant QB as QBBrain
  participant LB as Linebacker brain
  participant WR as Receiver brain
  Sim->>QB: decide(agent, view)
  QB-->>Sim: FakeHandoffAction
  Sim->>St: add cue HANDOFF, real = false
  Note over LB: notices after notice_delay
  Sim->>LB: decide(agent, view)
  LB->>LB: believes_cue(cue)
  alt bites on the fake
    LB-->>Sim: MoveAction toward the line
    WR-->>Sim: MoveAction into the space behind him
    Note over LB: sees no ball, recovers to Coverage
  else stays home
    LB-->>Sim: MoveAction in Coverage
  end
  Sim->>QB: decide(agent, view)
  alt receiver looks open
    QB-->>Sim: ThrowAction
  else covered
    QB-->>Sim: next read or ScrambleAction
  end
```

## 15. Zone defender

```mermaid
stateDiagram-v2
  direction TB
  state "Drop to zone" as Drop
  state "Scan, watch QB" as Scan
  state "Carry receiver" as Carry
  state "Pass him off" as Pass
  state "Break on ball" as Break
  state "Pursuit" as Purs
  [*] --> Drop : SNAP
  Drop --> Scan : reaches landmark
  Scan --> Carry : receiver enters zone
  Carry --> Pass : receiver nears the edge
  Pass --> Scan : teammate picks him up
  Pass --> Carry : no teammate there
  Scan --> Break : BALL_THROWN noticed
  Carry --> Break : BALL_THROWN noticed
  Drop --> Purs : believes HANDOFF
  Scan --> Purs : QB crosses the line
  Break --> Purs : pass is caught
  Purs --> [*]
```

## 16. Field goal

```mermaid
flowchart TB
  S((Snap)) --> A{"Clean snap and hold?"}
  A -- no --> L["Ball LOOSE or holder scrambles"]
  A -- yes --> F{"Fake called?"}
  F -- yes --> N["Holder uses QBBrain or CarrierBrain"]
  N --> O["Normal pass or run"]
  F -- no --> K["KickAction, KickModel.launch"]
  K --> B{"Rusher reaches kick path?"}
  B -- yes --> Q["Ball LOOSE after block"]
  Q --> R["LooseBallModel, either team may return it"]
  L --> R
  B -- no --> G{"Through the uprights?"}
  G -- yes --> P["Field goal, 3 points"]
  G -- no --> M{"Short and fielded?"}
  M -- yes --> T["ReturnerBrain"]
  M -- no --> D["Miss, defense gets the ball"]
```

---

# Management

## 17. Management overview

`Team`, `Player` and `Coach` are the same classes the match engine uses. Only player contracts count against the cap.

```mermaid
classDiagram
  direction TB
  class League {
    +year: int
    +rules: LeagueRules
    +advance_phase()
  }
  class Calendar {
    +events: List~CalendarEvent~
    +next_event() CalendarEvent
  }
  class Inbox {
    +decisions: List~Decision~
    +must_answer() List
  }
  class Season {
    +phase: SeasonPhase
    +schedule: List~Fixture~
    +standings: Standings
    +advance_week()
  }
  class MatchRunner {
    <<interface>>
    +play(fixture) GameResult
  }
  class FullMatch {
    uses GameSimulator
  }
  class QuickMatch {
    uses MatchupTable
  }
  class Team {
    +roster: List~Player~
    +depth_chart: DepthChart
    +staff: CoachingStaff
  }
  class FrontOffice {
    <<abstract>>
    see diagram 18
  }
  class Owner {
    see diagram 18
  }
  class RosterManager {
    see diagram 36
  }
  class SalaryCap {
    +limit: money
    +space(year) money
  }
  class Contract {
    +years: List~ContractYear~
    +guaranteed: money
    +cap_hit(year) money
  }
  class Player {
    +age: int
    +ratings: Ratings
    -potential: hidden
    +morale, bond, personality
  }
  class Coach {
    see diagram 8
  }
  class DevelopmentModel {
    +weekly(player)
    +offseason(player)
  }
  class Draft {
    see diagram 19
  }
  class CoachMarket {
    see diagram 34
  }
  League "1" *-- "many" Season
  League "1" *-- "1" Calendar
  Calendar ..> Inbox : sends decisions
  FrontOffice "1" *-- "1" Inbox
  League "1" *-- "many" Team
  League "1" *-- "many" Draft
  Season --> MatchRunner
  MatchRunner <|.. FullMatch
  MatchRunner <|.. QuickMatch
  Team "1" *-- "1" FrontOffice
  Team "1" *-- "1" Owner
  Team "1" *-- "1" SalaryCap
  Team "1" *-- "1" RosterManager
  Team "1" o-- "many" Player
  Team "1" o-- "many" Coach
  FrontOffice --> Draft
  FrontOffice --> CoachMarket
  SalaryCap "1" o-- "many" Contract : player deals only
  Player "1" --> "0..1" Contract
  Coach "1" --> "0..1" Contract
  DevelopmentModel ..> Player : changes ratings
```

## 18. General managers and owners

```mermaid
classDiagram
  direction TB
  class Owner {
    +goals: List~Goal~
    +trust: float
    +set_goals(season)
    +review(season) Verdict
    +demand(team) Request
    +react(decision)
  }
  class OwnerPersonality {
    +patience: int
    +ambition: int
    +spending: int
    +meddling: int
    +star_power: int
  }
  class FrontOffice {
    <<abstract>>
    +job_security: float
    +reputation: float
    +make_offer(player)
    +propose_trade(team)
    +answer_trade(trade) Answer
    +make_pick(draft) Prospect
    +hire(coach)
    +fire(coach)
  }
  class HumanFrontOffice {
    you decide
  }
  class AIFrontOffice {
    +strategy: TeamStrategy
    +choose_strategy()
  }
  class TeamStrategy {
    <<enumeration>>
    CONTEND
    RETOOL
    REBUILD
  }
  class GeneralManager {
    +name: str
  }
  class GMSkill {
    +talent_judgment: int
    +negotiation: int
    +cap_management: int
  }
  class GMPersonality {
    +win_now: int
    +trade_appetite: int
    +draft_focus: int
    +risk_tolerance: int
    +loyalty: int
    +cap_discipline: int
  }
  class AssetValuer {
    +value(asset, strategy, gm) float
  }
  class Trade {
    +sends: List~Asset~
    +receives: List~Asset~
    +is_legal(rules) bool
  }
  class Asset {
    <<interface>>
    player or draft pick
  }
  Owner "1" *-- "1" OwnerPersonality
  Owner --> FrontOffice : sets goals, trust feeds job security
  FrontOffice <|-- HumanFrontOffice
  FrontOffice <|-- AIFrontOffice
  AIFrontOffice --> "1" GeneralManager : thinks as
  AIFrontOffice --> TeamStrategy
  AIFrontOffice --> AssetValuer
  GeneralManager "1" *-- "1" GMSkill
  GeneralManager "1" *-- "1" GMPersonality
  FrontOffice ..> Trade : proposes, answers
  AssetValuer ..> Asset : values
  Trade "1" o-- "many" Asset
```

## 19. Draft classes

Only `ScoutingDepartment` studies a prospect directly. Everything else works from its reports.

```mermaid
classDiagram
  direction TB
  class Draft {
    +order: List~DraftPick~
    +available: List~Prospect~
    +clock: float
    +start_pick()
    +submit_pick(team, prospect)
    +swap_picks(trade)
  }
  class DraftPick {
    +year: int
    +round: int
    +original_team: Team
    +owner: Team
  }
  class Asset {
    <<interface>>
    player or draft pick
  }
  class Prospect {
    +name, position, age
    +combine_results
    +body: Body
    -true_ratings: Ratings
    -tendencies: PlayerTendencies
    -weapon: Weapon or None
    +to_player() Player
  }
  class ScoutingDepartment {
    +quality: int
    +scout(prospect, hours) ScoutReport
  }
  class ScoutReport {
    +rating_ranges: Map
    +tendency_hints: List
    +confidence: float
  }
  class TeamBoard {
    +grades: Map
    +needs: Map
    +best_available(draft) Prospect
  }
  class FrontOffice {
    <<abstract>>
    see diagram 18
  }
  class TradeFinder {
    +find_targets(draft, board) Trade
  }
  class AssetValuer {
    +value(asset, strategy, gm) float
  }
  class Trade {
    +sends, receives
    +is_legal(rules) bool
  }
  class FitModel {
    +fit(prospect_report, coach) float
  }
  class Player
  Draft "1" *-- "many" DraftPick
  Draft "1" o-- "many" Prospect
  DraftPick ..|> Asset
  Player ..|> Asset
  Prospect ..> Player : becomes
  ScoutingDepartment ..> Prospect : studies
  ScoutingDepartment ..> ScoutReport : creates
  FrontOffice "1" *-- "1" TeamBoard
  FrontOffice "1" *-- "1" ScoutingDepartment
  FrontOffice --> TradeFinder
  FrontOffice --> FitModel
  FrontOffice ..> Draft : picks from
  TeamBoard "1" o-- "many" ScoutReport
  FitModel ..> ScoutReport : reads
  TradeFinder --> AssetValuer
  TradeFinder ..> Trade : proposes
  Trade "1" o-- "many" Asset
```

## 20. On the clock in the draft

```mermaid
sequenceDiagram
  participant D as Draft
  participant You as Your FrontOffice
  participant F as FitModel
  participant O as Owner
  participant AI as Other FrontOffice
  D->>You: start_pick()
  O->>You: demand(take the star)
  You->>You: best_available(draft)
  You->>F: fit(report, coach)
  F-->>You: warning, coach prefers safe throwers
  D->>AI: your pick is on the clock
  AI->>AI: find_targets(draft, board)
  AI->>You: propose_trade(offer)
  opt you want more
    You->>AI: counter offer
    AI-->>You: accept, refuse or adjust
  end
  alt accept the trade
    You->>D: swap_picks(trade)
    D->>AI: start_pick()
    AI->>D: submit_pick(prospect)
  else make the pick
    You->>D: submit_pick(prospect)
  else clock runs out
    D->>You: next team may pick first
  end
  O->>O: react(decision), trust changes
  O->>You: job_security updated
  D->>AI: all teams refresh their boards
  Note over D,AI: repeat for the next pick
```

## 21. Morale and bonds

`Morale` is his mood this week. `Bond` is how much he loves the coach and the team, and it builds over years.

```mermaid
classDiagram
  direction TB
  class Player {
    +morale: Morale
    +bond: Bond
    +personality: PlayerPersonality
  }
  class Morale {
    +value: float
    +recent_events: List
    +drift()
  }
  class Bond {
    +with_coach: float
    +with_team: float
    +history: List
    +discount() float
  }
  class PlayerPersonality {
    +loyalty: int
    +ambition: int
    +money: int
    +ego: int
    +leadership: int
  }
  class Promise {
    +kind: PromiseKind
    +deadline: Week
    +status: open, kept, broken or released
  }
  class MoraleEvent {
    +kind: EventKind
    +amount: float
  }
  class LockerRoom {
    +leaders: List~Player~
    +spread_mood()
  }
  class RelationshipModel {
    +apply(event, player)
    +check_promises(week)
    +on_coach_fired(coach)
  }
  class FatigueModel {
    +effective(ratings, condition, morale)
  }
  class DevelopmentModel {
    +weekly(player)
    +offseason(player)
  }
  class FrontOffice {
    <<abstract>>
    +make_promise(player, promise)
    +talk_to(player, topic)
  }
  Player "1" *-- "1" Morale
  Player "1" *-- "1" Bond
  Player "1" *-- "1" PlayerPersonality
  Player "1" o-- "many" Promise
  FrontOffice ..> Promise : makes
  RelationshipModel ..> MoraleEvent : reads
  RelationshipModel ..> Promise : checks
  RelationshipModel ..> Morale : updates
  RelationshipModel ..> Bond : updates
  RelationshipModel ..> PlayerPersonality : decides how much he cares
  LockerRoom "1" o-- "many" Player
  LockerRoom ..> Morale : spreads
  FatigueModel ..> Morale : small effort effect
  DevelopmentModel ..> Bond : trust speeds growth
```

## 22. Contract talks

A player's cap hit each year is his salary, plus his share of the signing bonus, plus likely incentives. The bonus is spread evenly over the deal, up to five years. If he leaves early, the unpaid shares become dead money.

```mermaid
classDiagram
  direction TB
  class Contract {
    +years: List~ContractYear~
    +signing_bonus: money
    +cap_hit(year) money
    +dead_money(year) money
    +restructure(year, amount)
    +extend(years, offer)
    +cut(timing) CapEffect
  }
  class ContractYear {
    +salary: money
    +guaranteed: money
    +bonus_share: money
    +incentives: List~Incentive~
    +team_option: bool
  }
  class Incentive {
    +goal: str
    +amount: money
    +likely: bool
  }
  class SalaryCap {
    +limit: money
    +rollover: money
    +dead_money(year) money
    +space(year) money
    +fits(contract) bool
  }
  class CapAdvisor {
    +explain(move) str
    +warn(years_ahead) List
    +suggest_ways_to_save(amount) List
  }
  class RookieScale {
    +contract_for(pick) Contract
  }
  class FranchiseTag {
    +one_year_price(position) money
  }
  class Negotiation {
    +rounds_left: int
    +submit(offer) Response
  }
  class ContractOffer {
    +years: int
    +salaries: List~money~
    +signing_bonus: money
    +guaranteed: money
    +incentives: List~Incentive~
    +promises: List~Promise~
  }
  class Agent {
    +toughness: int
    +patience: int
    +asking_price(market, bond, personality) money
    +respond(offer) Response
  }
  class MarketModel {
    +value(player) money
  }
  class Bond
  class PlayerPersonality
  class FrontOffice {
    <<abstract>>
    +make_offer(player)
    +use_tag(player)
  }
  Contract "1" *-- "many" ContractYear
  ContractYear "1" o-- "many" Incentive
  SalaryCap "1" o-- "many" Contract
  CapAdvisor ..> SalaryCap : reads future years
  CapAdvisor ..> Contract : finds savings
  RookieScale ..> Contract : creates
  FranchiseTag ..> Contract : creates one-year deal
  FrontOffice --> Negotiation : opens
  FrontOffice --> CapAdvisor : asks
  FrontOffice ..> FranchiseTag : may use
  Negotiation --> Agent
  Negotiation ..> ContractOffer : receives
  Negotiation ..> Contract : creates if accepted
  Agent --> MarketModel
  Agent ..> Bond : gives a discount
  Agent ..> PlayerPersonality : knows what he wants
```

## 23. Injuries and practice

Injuries come from what happened on the play. Practice time decides who knows the playbook.

```mermaid
classDiagram
  direction TB
  class InjuryModel {
    +check_injury(hit, agent) Injury or None
    +frequency_setting: float
  }
  class Hit {
    +force: float
    +blind_side: bool
    +body_part
  }
  class Injury {
    +kind: InjuryKind
    -true_weeks: int
    +lasting_effects: Map
  }
  class MedicalStaff {
    +quality: int
    +estimate(injury) WeeksRange
    +reinjury_risk(player) float
  }
  class PlayerCondition {
    +energy, condition
    +health: float
    +injuries: List~Injury~
  }
  class PracticePlan {
    +starter_share: float
    +focus: List~Concept~
  }
  class PlaybookKnowledge {
    +known_concepts: Map
    +learn(reps)
    +mistake_chance(concept) float
  }
  class Player
  class Team
  class CoachAI {
    +trim_playbook(knowledge)
  }
  class RelationshipModel {
    +apply(event, player)
  }
  InjuryModel ..> Hit : reads
  InjuryModel ..> Injury : creates
  PlayerCondition "1" *-- "many" Injury
  MedicalStaff ..> Injury : estimates
  Team "1" *-- "1" MedicalStaff
  Team "1" *-- "1" PracticePlan
  Player "1" *-- "1" PlaybookKnowledge
  PracticePlan ..> PlaybookKnowledge : builds
  CoachAI ..> PlaybookKnowledge : calls what players know
  RelationshipModel ..> PlayerCondition : reacts if he is rushed back
```

## 24. The year

Dates follow the NFL's usual order. Keep them in `LeagueRules` as data, because the league moves them.

```mermaid
stateDiagram-v2
  direction TB
  state "Coaching changes, January" as Coach
  state "Scouting and tags, February" as Scout
  state "Free agency, March" as FA
  state "Draft, April" as Draft
  state "Learn the playbook, May and June" as Spring
  state "Training camp, July and August" as Camp
  state "Final roster cuts, late August" as Cuts
  state "Regular season, September to January" as Reg
  state "Playoffs, January and February" as Post
  [*] --> Coach
  Coach --> Scout : staff hired
  Scout --> FA : contracts expire
  FA --> Draft : needs are clearer
  Draft --> Spring : rookies join
  Spring --> Camp
  Camp --> Cuts : position battles decided
  Cuts --> Reg : must be under roster limit
  Reg --> Reg : one week at a time
  Reg --> Post : good enough
  Reg --> Coach : season over
  Post --> Coach : eliminated or champions
```

## 25. One week

The order is fixed, so every team works from the same information.

```mermaid
flowchart TB
  A["Monday: injury reports, morale and bonds update"] --> B["Owner and media react"]
  B --> C["Tuesday: signings, trades, injured list"]
  C --> D["Wednesday to Friday: practice plan"]
  D --> E["Coach builds GamePlan for the opponent"]
  E --> F["Saturday: set depth chart, final health check"]
  F --> G{"Any decision still waiting?"}
  G -- yes --> H["Stop and ask, or let staff decide"]
  H --> I
  G -- no --> I["Game day"]
  I --> J{"Watching this game?"}
  J -- yes --> K["FullMatch"]
  J -- no --> L["QuickMatch"]
  K --> M["Save results, standings and stats"]
  L --> M
  M --> N{"Week left in season?"}
  N -- yes --> A
  N -- no --> O["Playoffs or offseason"]
```

## 26. Free agency and holdouts

Offers are collected in rounds, so every team bids before any player decides.

```mermaid
classDiagram
  direction TB
  class FreeAgencyMarket {
    +available: List~Player~
    +round: int
    +collect_offers()
    +resolve_round()
  }
  class Bid {
    +team: Team
    +offer: ContractOffer
    +promised_role: Role
  }
  class DecisionModel {
    +score(bid, player) float
    +choose(bids, player) Bid or wait
  }
  class Agent {
    +patience: int
    +leak_interest()
  }
  class PlayerPersonality {
    +loyalty, ambition
    +money, ego
  }
  class Bond
  class MarketModel {
    +value(player) money
    +update(signings)
  }
  class FrontOffice {
    <<abstract>>
    +reputation: float
    +place_bid(player, offer)
    +match_offer(bid)
  }
  class Holdout {
    +player: Player
    +demand: money
    +weeks_missed: int
    +fines: money
    +resolve(choice)
  }
  class PlaybookKnowledge
  class LockerRoom
  FrontOffice ..> Bid : places
  FreeAgencyMarket "1" o-- "many" Bid
  FreeAgencyMarket --> MarketModel : prices move each round
  FreeAgencyMarket --> DecisionModel
  DecisionModel ..> PlayerPersonality : weighs money, winning, role
  DecisionModel ..> Bond : loyalty to old team
  DecisionModel ..> FrontOffice : checks reputation
  Agent ..> FreeAgencyMarket : stalls or leaks
  Agent ..> Holdout : may advise
  Holdout ..> PlaybookKnowledge : fades while away
  Holdout ..> LockerRoom : teammates take sides
```

## 27. Player development

Bench players still grow. `playing_time_factor()` runs from 0.5 with practice only to 1.0 for a full-time starter, so zero snaps never means zero growth. It shrinks after a second year on the bench. Game speed, such as reading a live defense and handling pressure, comes mostly from real snaps.

```mermaid
classDiagram
  direction TB
  class DevelopmentModel {
    +weekly(player)
    +offseason(player)
    -growth(player, rating) float
    -decline(player, rating) float
  }
  class AgeCurve {
    +rating_group: physical, technical or mental
    +peak_start: int
    +peak_end: int
    +rate(age) float
  }
  class Potential {
    -ceiling: Map
    -work_ethic: int
    +gap(rating) float
  }
  class GrowthFactors {
    +snaps: float
    +practice_reps: float
    +years_on_bench: int
    +playing_time_factor() float
    +coach_development: int
    +bond: float
    +scheme_fit: float
    +mentor: Player or None
  }
  class Confidence {
    +value: float
    +on_result(result)
  }
  class DevelopmentEvent {
    +kind: breakout, setback or position change
    +cause: str
  }
  class PlayerTendencies {
    +drift(coach)
  }
  class PracticePlan {
    +starter_share: float
  }
  class Player {
    +age: int
    +ratings: Ratings
  }
  class Injury {
    +lasting_effects: Map
  }
  Player "1" *-- "1" Potential
  Player "1" *-- "1" Confidence
  DevelopmentModel --> AgeCurve
  DevelopmentModel ..> GrowthFactors : multiplies
  PracticePlan ..> GrowthFactors : gives practice reps
  DevelopmentModel ..> Potential : slows near the ceiling
  DevelopmentModel ..> Confidence : speeds or stalls growth
  DevelopmentModel ..> Injury : applies lasting effects
  DevelopmentModel ..> PlayerTendencies : small yearly drift
  DevelopmentModel ..> DevelopmentEvent : records why
  DevelopmentModel ..> Player : changes ratings
```

---

# Defensive tricks

## 28. Stunts and disguises

A stunt attacks who blocks whom. A disguise attacks what the quarterback believes before the snap.

```mermaid
classDiagram
  direction TB
  class DefensiveCall {
    +front, coverage
    +blitzers: List
    +stunts: List~Stunt~
    +disguise: Disguise or None
  }
  class Stunt {
    +penetrator: PlayerAgent
    +looper: PlayerAgent
    +loop_time: float
  }
  class Disguise {
    +shown_coverage: CoverageType
    +rotate_at: float
    +late_movers: List
  }
  class PassRush {
    +gap: Gap
    +delay: float
    +stunt: Stunt or None
  }
  class BlockModel {
    +exchange(blockers, rushers) Result
  }
  class LineChemistry {
    +shared_snaps: Map
    +exchange_chance(a, b) float
  }
  class PreSnapSimulator {
    +line_up(shown_look)
  }
  class QBBrain {
    +read_defense(view) Guess
    -recheck_after_snap(view)
  }
  class Cue {
    SAFETY_ROTATION
  }
  class Protection {
    +assign(rushers)
  }
  DefensiveCall "1" *-- "many" Stunt
  DefensiveCall "1" *-- "0..1" Disguise
  Stunt ..> PassRush : sets both paths
  BlockModel ..> PassRush : rushers cross
  BlockModel --> LineChemistry : can they switch cleanly
  Protection ..> Stunt : does not know it is coming
  PreSnapSimulator ..> Disguise : lines up in the false look
  Disguise ..> Cue : added when safeties move
  QBBrain ..> PreSnapSimulator : guesses from what he sees
  QBBrain ..> Cue : corrects if he notices
```

---

# One-on-one contests

## 29. Catching a pass

The same steps apply to defenders, so interceptions and dropped interceptions come from the same code. Check the ball's whole path each step, because a fast pass moves more than two yards in 0.1 seconds.

```mermaid
flowchart TB
  S((Ball in the air)) --> A{"Path passes within anyone's reach?"}
  A -- no --> B{"Hit the ground?"}
  B -- no --> S
  B -- yes --> I["Incomplete"]
  A -- yes --> C["Each player in reach picks a CatchAction"]
  C --> D{"1. Who gets a hand on it?"}
  D -- nobody --> B
  D -- "first player there" --> E{"2. Clean hands?"}
  E -- "no, dropped" --> I
  E -- "no, tipped" --> T["Ball tipped, new path"]
  T --> S
  E -- yes --> F{"3. Holds on through contact?"}
  F -- "no, knocked away" --> I
  F -- "no, popped up" --> T
  F -- yes --> G{"4. Both feet in bounds?"}
  G -- no --> I
  G -- yes --> H["Set secured_at"]
  H --> J{"Which team?"}
  J -- offense --> K["Catch, use CarrierBrain"]
  J -- defense --> L["Interception, add POSSESSION_CHANGED cue"]
  K --> M["Losing it from here is a fumble"]
  L --> M
```

## 30. Making a tackle

A tackle is a short struggle, not one roll. `Body` weight and speed give each player momentum. A controlled approach misses less, but gives up ground. Hits go to `InjuryModel`, and grabs go to `FoulModel` for facemasks and horse collars.

```mermaid
flowchart TB
  S((Carrier in range)) --> A["Defender picks TackleAction: approach and kind"]
  A --> B{"1. In position?"}
  B -- no --> P["Runs past, OFF_BALANCE"]
  B -- yes --> C{"2. Solid contact?"}
  C -- "no, juked or stiff-armed" --> Q["Broken tackle, OFF_BALANCE"]
  C -- yes --> F{"Ball knocked out?"}
  F -- yes --> L["Ball LOOSE, use LooseBallModel"]
  F -- no --> G["Start TackleEngagement with grip"]
  G --> H["Each step: grip against leg drive and momentum"]
  H --> J{"Another defender arrives?"}
  J -- yes --> K["Joins, adds grip, may go for the strip"]
  K --> M
  J -- no --> M{"3. What gives?"}
  M -- "still fighting" --> H
  M -- "ball stripped" --> L
  M -- "grip lost" --> Q
  M -- "knee down, out of bounds or stopped" --> D["Play DEAD at forward progress"]
  P --> R["Carrier keeps running, others pursue"]
  Q --> R
  R --> S
```

## 31. Pass block against pass rush

Leverage runs from 0 to 100, and the rusher is free at 100. A tackle protects a spot, not the quarterback himself, so a quarterback who drifts too deep gives up the edge. `MatchupMemory` lives in `GameState`, so both players learn each other's habits over the game.

```mermaid
flowchart TB
  S((Snap)) --> A["Tackle moves on the count, rusher reacts to SNAP"]
  A --> B["Tackle picks PassSetAction, rusher picks RushMoveAction"]
  B --> C["Contact: compare set, move, body and ratings"]
  C --> D["Each step: update leverage and side"]
  D --> E{"Rusher tries a counter?"}
  E -- yes --> F{"Tackle expected it?"}
  F -- yes --> G["Tackle recovers, leverage drops"]
  F -- no --> H["Off balance, leverage jumps"]
  E -- no --> I{"Leverage at 100?"}
  G --> I
  H --> I
  I -- no --> J{"Ball gone or play over?"}
  J -- no --> D
  J -- yes --> W["Blocker held up"]
  I -- yes --> K["Rusher free, rush_pressure rises"]
  K --> L{"Tackle grabs him?"}
  L -- yes --> M["FoulModel checks for holding"]
  L -- no --> N["Interrupts the QB's timer"]
  M --> N
  N --> O["Log pressure_credit: rusher, blocker or QB at fault"]
  W --> P["Both record habits in MatchupMemory"]
  O --> P
```

## 32. Run blocking

The goal is to move a defender and stay between him and the lane, then find the next one. The engine never says a hole opened. `CarrierBrain` finds space between moving bodies.

```mermaid
flowchart TB
  S((Snap)) --> A["RunScheme gives each lineman a target"]
  A --> B{"Double-team called?"}
  B -- no --> C["Single block: drive, reach, pull or cut"]
  B -- yes --> D["Two blockers push the same defender"]
  D --> E{"Linebacker commits, or first block secure?"}
  E -- "not yet" --> D
  E -- yes --> F["One leaves with ClimbAction"]
  F --> G{"Reaches the linebacker in time?"}
  G -- yes --> H["Second block starts"]
  G -- no --> I["Linebacker is free"]
  F --> J["Partner finishes alone, may lose him"]
  C --> K["Each step: update push and sealed"]
  H --> K
  J --> K
  K --> L["CarrierBrain scores lanes from real positions"]
  I --> L
  L --> M{"Good lane now?"}
  M -- "no, and he is patient" --> K
  M -- "no, and out of time" --> N["Hits the best crease he has"]
  M -- yes --> O["Accelerates through"]
```

## 33. Receiver against press coverage

The first second decides whether the route is on time. NFL rules allow the corner to make contact only within five yards of the line.

```mermaid
flowchart TB
  S((Snap)) --> A["Receiver picks ReleaseAction, corner picks PressAction"]
  A --> B{"Corner technique?"}
  B -- jam --> C{"Hands land?"}
  C -- yes --> D["Hand fight, receiver loses time"]
  C -- "no, whiffs" --> E["Receiver runs free, corner OFF_BALANCE"]
  B -- mirror --> F{"Guessed the release?"}
  F -- yes --> D
  F -- no --> G["Clean release, half a step ahead"]
  B -- bail --> H["Free release, corner stays deep"]
  D --> I{"Past five yards?"}
  I -- "no" --> J{"Receiver breaks loose?"}
  J -- no --> D
  J -- yes --> K["Route continues, time_behind grows"]
  I -- "yes, still grabbing" --> L["FoulModel checks illegal contact or holding"]
  L --> K
  E --> M["Route on time"]
  G --> M
  H --> M
  K --> N{"QB notices he is late?"}
  N -- yes --> O["Waits or moves to the next read"]
  N -- no --> P["Throws to an empty spot"]
```

---

# Coaches and your career

## 34. Coaching staff and career

Getting fired is not the end of the game. `ManagerCareer` follows you, not the team.

```mermaid
classDiagram
  direction TB
  class ManagerCareer {
    +jobs: List~Job~
    +record: Record
    +reputation: float
    +job_offers() List
    +accept(job)
  }
  class HumanFrontOffice
  class Team
  class Owner {
    +trust: float
    +review(season) Verdict
  }
  class OwnerMeeting {
    +evidence: TeamReport
    +hold(owner) Outcome
  }
  class TeamReport {
    +close_game_record
    +injury_cost: float
    +schedule_strength: float
    +young_player_growth: float
    +luck: float
  }
  class CoachingStaff {
    +head_coach: Coach
    +coordinators: List~Coach~
    +position_coaches: List~Coach~
    +chemistry: float
    +promote_interim(coach)
  }
  class Coach {
    +skill, philosophy, personality
    +loyal_assistants: List~Coach~
    +mentor: Coach or None
  }
  class CoachMarket {
    +openings: List~Job~
    +candidates: List~Coach~
    +resolve_offers()
  }
  class Interview {
    +questions: List
    +hints: List
    +accuracy: float
  }
  class RelationshipModel {
    +on_coach_fired(coach)
  }
  class PlaybookKnowledge
  ManagerCareer "1" --> "0..1" HumanFrontOffice : current job
  HumanFrontOffice --> Team : runs
  Team "1" *-- "1" CoachingStaff
  Team "1" *-- "1" Owner
  CoachingStaff "1" o-- "many" Coach
  HumanFrontOffice --> OwnerMeeting : asks for
  OwnerMeeting ..> TeamReport : shows evidence
  OwnerMeeting ..> Owner : changes trust
  HumanFrontOffice --> CoachMarket : searches
  CoachMarket --> Interview
  Interview ..> Coach : gives hints about
  CoachMarket ..> ManagerCareer : candidates check reputation
  RelationshipModel ..> CoachingStaff : bonds break when a coach leaves
  CoachingStaff ..> PlaybookKnowledge : new system resets part of it
```

## 35. A losing season

```mermaid
flowchart TB
  S((Bad stretch)) --> A["Owner trust drops with each loss"]
  A --> B{"Trust below his limit?"}
  B -- yes --> X["You are fired"]
  B -- no --> C["Read TeamReport: luck, injuries, schedule, growth"]
  C --> D{"What do you do?"}
  D -- "keep the coach" --> A2["Play on"]
  D -- "make your case" --> E{"Evidence convinces him?"}
  E -- yes --> F["Trust rises for now"]
  E -- no --> G["Trust drops"]
  D -- "fire a coordinator" --> H["Small change, head coach trusts you less"]
  D -- "fire the head coach" --> I["Bonds break, interim takes over"]
  I --> J["Interviews, rival teams compete"]
  J --> K["New coach brings staff and playbook"]
  K --> L["PlaybookKnowledge drops, slow start"]
  F --> A2
  G --> A2
  H --> A2
  L --> A2
  A2 --> M{"Results improve?"}
  M -- yes --> N((Trust recovers))
  M -- no --> A
  X --> O["ManagerCareer: wait for job offers"]
  O --> P{"Offer you like?"}
  P -- yes --> Q((New team))
  P -- no --> O
```

---

# Roster rules

## 36. Roster and waivers

NFL limits for 2026, kept in `LeagueRules` as data because they change:

| Rule | 2026 value |
|---|---|
| Training camp roster | 90 |
| Active roster | 53 |
| Players who can play in a game | 48 |
| Practice squad | 16, plus one international player |
| Practice squad veterans with no experience limit | 6 |
| Practice squad call-ups | 2 a game, 3 times per player |
| Players who go through waivers when cut | Fewer than four accrued seasons |
| Waiver order | Last draft order for three weeks, then current standings |
| Injured list | At least four games, eight returns a season |

```mermaid
classDiagram
  direction TB
  class LeagueRules {
    +active_limit: int
    +practice_squad_limit: int
    +game_day_limit: int
    +injured_list_minimum: int
  }
  class RosterManager {
    +active: List~Player~
    +practice_squad: List~Player~
    +injured_list: List~Player~
    +apply(move)
    +problems(rules) List
  }
  class RosterMove {
    <<abstract>>
    +is_legal(rules) bool
  }
  class CutMove {
    +player: Player
    +handshake: Promise or None
  }
  class InjuredListMove {
    +player: Player
    +can_return: bool
  }
  class CallUpMove {
    +player: Player
    +times_used: int
  }
  class WaiverWire {
    +players: List~Player~
    +order: List~Team~
    +submit_claim(team, player, drop)
    +resolve()
  }
  class WaiverClaim {
    +team: Team
    +player: Player
    +drop: Player
  }
  class ClaimRisk {
    +estimate(player) float
  }
  class TeamBoard {
    +grades: Map
  }
  class FreeAgencyMarket
  class SalaryCap
  RosterManager ..> LeagueRules : checks
  RosterManager ..> RosterMove : applies
  RosterMove <|-- CutMove
  RosterMove <|-- InjuredListMove
  RosterMove <|-- CallUpMove
  CutMove ..> WaiverWire : younger players
  CutMove ..> FreeAgencyMarket : veterans, or unclaimed
  CutMove ..> SalaryCap : may leave dead money
  WaiverWire "1" o-- "many" WaiverClaim
  WaiverClaim ..> TeamBoard : other teams use their own grades
  ClaimRisk ..> TeamBoard : your staff guesses
```

## 37. Cut day

```mermaid
flowchart TB
  S((Camp ends)) --> A["Coach and scouts rank every player"]
  A --> B{"Over 53?"}
  B -- no --> P["Build practice squad"]
  B -- yes --> C["Pick someone to move"]
  C --> D{"How?"}
  D -- trade --> T["Offer him before the deadline"]
  D -- "injured list" --> I["Misses at least four games"]
  D -- cut --> E{"Fewer than four seasons?"}
  E -- "no, veteran" --> F["Free to sign anywhere at once"]
  F --> G{"Handshake deal to return?"}
  G -- yes --> H["Bond decides whether he keeps it"]
  G -- no --> B
  E -- yes --> W["WaiverWire: teams claim in order"]
  W --> X{"Claimed?"}
  X -- yes --> Y["Gone to a rival"]
  X -- no --> Z["Free agent, can join your practice squad"]
  T --> B
  I --> B
  H --> B
  Y --> B
  Z --> B
  P --> Q["Scan other teams' cuts, make your own claims"]
  Q --> R((Week 1))
```

---

# Team budget

## 38. Budget and stadium

Pays for everything except players. Set once a year, or let staff spread the stars evenly.

```mermaid
classDiagram
  direction TB
  class Owner {
    +spending: int
    +give_budget(season) Budget
    +offer_stadium() StadiumProject
  }
  class Budget {
    +stars: int
    +reasons: List~str~
    +coaching: 1 to 5
    +scouting: 1 to 5
    +medical: 1 to 5
    +facilities: 1 to 5
    +spread_evenly()
  }
  class StadiumProject {
    +stars_lost_per_year: int
    +years_left: int
    +stars_gained_after: int
  }
  class CoachMarket
  class ScoutingDepartment {
    +quality: int
  }
  class MedicalStaff {
    +quality: int
  }
  class DevelopmentModel
  class DecisionModel
  class FatigueModel
  Owner --> Budget : sets each January
  Owner ..> StadiumProject : may offer
  StadiumProject ..> Budget : costs now, pays later
  Budget ..> CoachMarket : better coaches say yes
  Budget ..> DevelopmentModel : coaching speeds growth
  Budget ..> ScoutingDepartment : sets quality
  Budget ..> MedicalStaff : sets quality
  Budget ..> DecisionModel : facilities attract free agents
  Budget ..> FatigueModel : facilities help recovery
```

---

# Media and fans

## 39. Press and fan mood

At most one question a week, and only when something worth asking about happened. You can always send a spokesperson. A public commitment counts as a `Promise`.

```mermaid
classDiagram
  direction TB
  class StoryFinder {
    +find(week) List~Story~
  }
  class Story {
    +kind: StoryKind
    +player: Player or None
    +facts: List
    +public_view: str
    +true_cause: str
    +heat: float
  }
  class PressQuestion {
    +story: Story
    +answers: List~Answer~
  }
  class Answer {
    +tone: back him, honest, take blame or dodge
    +effects_preview: List~str~
    +promise: Promise or None
  }
  class Spokesperson {
    +answer_for_you(question)
  }
  class FanBase {
    +mood: float
    +expectations: float
    +favorites: List~Player~
    +update(results, stories)
  }
  class EventLog {
    +pressure_credit
  }
  class Inbox
  class RelationshipModel {
    +apply(event, player)
  }
  class LockerRoom
  class Promise
  class Owner {
    +trust: float
  }
  class Budget {
    +stars: int
  }
  class PreSnapSimulator {
    +crowd_noise: float
  }
  StoryFinder ..> EventLog : reads what really happened
  StoryFinder ..> Story : creates
  Story "1" --> "0..1" PressQuestion
  PressQuestion ..> Inbox : arrives in
  PressQuestion "1" *-- "3..4" Answer
  Spokesperson ..> PressQuestion : safe, small effect
  Answer ..> RelationshipModel : player reacts by personality
  Answer ..> LockerRoom : teammates hear it
  Answer ..> Promise : may create
  Answer ..> FanBase : fans react
  FanBase ..> Owner : pressure on trust
  FanBase ..> Budget : happy fans add a star
  FanBase ..> PreSnapSimulator : louder home crowd
```

---

# League history

## 40. Records, awards and legacy

Keep season totals and a few saved highlights, not every play. `QuickMatch` must produce player statistics too, or records would only count games you watched.

```mermaid
classDiagram
  direction TB
  class LeagueHistory {
    +seasons: List~SeasonSummary~
    +champions: List~Team~
    +close_season(season)
  }
  class StatBook {
    +season_totals: Map
    +career_totals: Map
    +add_game(result)
  }
  class RecordBook {
    +league_records: Map
    +team_records: Map
    +near_record(player) List
    +check(stats) List~BrokenRecord~
  }
  class AwardVoting {
    +vote(season) List~Award~
  }
  class CareerStory {
    +player: Player
    +moments: List~Moment~
    +teams: List~Team~
    +awards: List~Award~
  }
  class Moment {
    +title: str
    +week: Week
    +highlight: List~Frame~
  }
  class RetirementModel {
    +thinking_about_it(player) float
    +decide(player) Decision
  }
  class HallOfFame {
    +waiting_years: int
    +ballot(year) List~Player~
    +vote(player) bool
  }
  class RetiredPlayer {
    +number_retired: bool
    +next_role: coach, scout, broadcaster or none
    +to_coach() Coach
  }
  class StoryFinder
  class FanBase
  class Bond
  class ManagerCareer {
    +legacy: float
  }
  LeagueHistory "1" *-- "1" StatBook
  LeagueHistory "1" *-- "1" RecordBook
  LeagueHistory "1" *-- "1" HallOfFame
  LeagueHistory --> AwardVoting
  RecordBook ..> StatBook : checks
  RecordBook ..> StoryFinder : near a record is a story
  AwardVoting ..> CareerStory : adds awards
  CareerStory "1" *-- "many" Moment
  RetirementModel ..> CareerStory : age, health, unfinished goals
  RetirementModel ..> Bond : may stay one more year for you
  RetirementModel ..> RetiredPlayer : creates
  HallOfFame ..> CareerStory : voters read it
  RetiredPlayer ..> FanBase : honoring him lifts the mood
  LeagueHistory ..> ManagerCareer : your titles and draft picks
```

---

# Not designed yet

- User interface screens
- Play-by-play commentary
- Save files

# Suggested build order

1. One receiver against one cornerback
2. Pass rush: five blockers against four rushers
3. Full pass play, 11 on 11
4. Run play
5. Full game with rules, clock, penalties and special teams
6. Mass testing against real NFL play-by-play
7. Management layer
