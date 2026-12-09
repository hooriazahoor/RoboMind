; RoboMind - domestic service robot mission domain (STRIPS + typing; solved with pyperplan)
;
; Resource limits (assignment constraint C7):
;   * battery  - discretised into levels; every move consumes one level ("next" chain),
;                charging restores the full level. Level 0 = the 10 % critical reserve.
;   * gripper  - ONE manipulator slot (gripper-free): the robot carries at most one item.
;   * charger  - ONE charging dock; usable only while charger-ok holds.
; Right-of-way: a pet heading into a hallway junction makes it busy; the robot must WAIT
; before entering (assumption A2).
; Hazards: a blocked zone (BlockedPassage) and a no-go zone (DropOff, the stair landing) simply
; lack (clear ?l), so the planner must route around them.

(define (domain domestic-service-robot)
  (:requirements :strips :typing)
  (:types robot location item level person)

  (:predicates
    (at ?r - robot ?l - location)
    (connected ?a - location ?b - location)
    (clear ?l - location)
    (junction-free ?l - location)
    (junction-busy ?l - location)
    (item-at ?i - item ?l - location)
    (holding ?r - robot ?i - item)
    (gripper-free ?r - robot)
    (battery ?r - robot ?b - level)
    (next ?hi - level ?lo - level)
    (full ?b - level)
    (charger-at ?l - location)
    (charger-ok ?l - location)
    (handover-point ?l - location)
    (person-at ?p - person ?l - location)
    (handed-over ?i - item ?p - person)
    (delivered ?i - item ?l - location))

  ; Drive to an adjacent, clear, free zone; consumes one battery level.
  (:action move
    :parameters (?r - robot ?from - location ?to - location ?hi - level ?lo - level)
    :precondition (and (at ?r ?from) (connected ?from ?to) (clear ?to) (junction-free ?to)
                       (battery ?r ?hi) (next ?hi ?lo))
    :effect (and (at ?r ?to) (not (at ?r ?from))
                 (battery ?r ?lo) (not (battery ?r ?hi))))

  ; Wait in the current zone until a pet has crossed the adjacent junction (right-of-way).
  (:action wait
    :parameters (?r - robot ?here - location ?j - location)
    :precondition (and (at ?r ?here) (connected ?here ?j) (junction-busy ?j))
    :effect (and (junction-free ?j) (not (junction-busy ?j))))

  (:action pick
    :parameters (?r - robot ?i - item ?l - location)
    :precondition (and (at ?r ?l) (item-at ?i ?l) (gripper-free ?r))
    :effect (and (holding ?r ?i) (not (item-at ?i ?l)) (not (gripper-free ?r))))

  (:action place
    :parameters (?r - robot ?i - item ?l - location)
    :precondition (and (at ?r ?l) (holding ?r ?i))
    :effect (and (item-at ?i ?l) (delivered ?i ?l) (gripper-free ?r) (not (holding ?r ?i))))

  ; Hand an item to a resident in the same room.
  (:action hand-over
    :parameters (?r - robot ?i - item ?l - location ?p - person)
    :precondition (and (at ?r ?l) (holding ?r ?i) (handover-point ?l) (person-at ?p ?l))
    :effect (and (handed-over ?i ?p) (gripper-free ?r) (not (holding ?r ?i))))

  (:action charge
    :parameters (?r - robot ?l - location ?b - level ?f - level)
    :precondition (and (at ?r ?l) (charger-at ?l) (charger-ok ?l) (battery ?r ?b) (full ?f))
    :effect (and (battery ?r ?f) (not (battery ?r ?b))))
)
