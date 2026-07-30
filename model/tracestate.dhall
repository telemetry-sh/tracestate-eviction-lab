let Input =
      { startingMembers : Natural
      , addedHops : Natural
      , hintPosition : Natural
      , criticalTraces : Natural
      , fallbackPercent : Natural
      }

in  \(input : Input) ->
      let capacity = 32

      let totalMembers = input.startingMembers + input.addedHops

      let evictedMembers = Natural/subtract capacity totalMembers

      let effectiveHintPosition = input.hintPosition + input.addedHops

      let hintSurvives =
            Natural/isZero
              (Natural/subtract capacity effectiveHintPosition)

      in  { experiment = "tracestate-eviction"
          , engine = "dhall"
          , config =
            { startingMembers = input.startingMembers
            , addedHops = input.addedHops
            , hintPosition = input.hintPosition
            , criticalTraces = input.criticalTraces
            , fallbackPercent = input.fallbackPercent
            }
          , summary =
            { capacity
            , totalMembersBeforeTruncation = totalMembers
            , finalMembers =
                if Natural/isZero evictedMembers then totalMembers else capacity
            , evictedMembers
            , effectiveHintPosition
            , hintSurvives
            , intendedKeptTraces = input.criticalTraces
            }
          }
